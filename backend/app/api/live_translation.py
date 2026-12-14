"""Authenticated WebSocket relay for Chrome-tab live translation and transcript capture."""
from __future__ import annotations

import asyncio
import base64
import binascii
import io
import json
import math
from urllib.parse import urlencode, urlsplit, urlunsplit
from uuid import UUID

import jwt
import structlog
import websockets
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models.entities import (
    User,
    VideoTranscriptSegment,
    VideoTranscriptSession,
)
from app.services.sarvam import (
    LANGUAGE_CODES,
    TTS_LANGUAGES,
    SarvamClient,
    SarvamNotConfigured,
    SarvamProviderError,
)
from app.services.video_clock import map_audio_range_to_video_time, normalize_media_clock_sample


logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/ai", tags=["live translation"])

TARGET_LANGUAGES = {"en", "bn", "hi", "ta", "te", "mr", "gu", "kn", "ml", "or", "pa"}
MAX_AUDIO_FRAME_BYTES = 16_000
MAX_TRANSCRIPT_SEGMENTS = 4000
MAX_TRANSCRIPT_CHARACTERS = 1_500_000
MAX_MEDIA_CLOCK_SAMPLES = 2400
MAX_VIDEO_FRAME_BASE64_CHARS = 350_000
MAX_VIDEO_FRAME_COUNT = 60
VIDEO_FRAME_SEQUENCE_BASE = 100_000
TRANSCRIPT_CONSENT_VERSION = "live-audio-v1"


def _provider_realtime_url() -> str:
    parsed = urlsplit(settings.sarvam_api_base_url.rstrip("/"))
    scheme = "wss" if parsed.scheme == "https" else "ws"
    query = urlencode(
        {
            "language_code": "auto",
            "model": "saaras:v4",
            "stream_type": "fast",
            "encoding": "linear16",
            "sample_rate": "16000",
            "endpointing": "vad",
            "return_timestamps": "true",
        }
    )
    return urlunsplit((scheme, parsed.netloc, "/speech-to-text-realtime/ws", query, ""))


def _token_from_subprotocols(header: str) -> str | None:
    for offered in header.split(","):
        protocol = offered.strip()
        if protocol.startswith("bv-token."):
            return protocol[len("bv-token."):]
    return None


def _short_language(code: str | None) -> str | None:
    if not isinstance(code, str) or not code.strip():
        return None
    normalized = code.strip().lower().replace("_", "-")
    short = normalized.split("-", 1)[0]
    return short if short in LANGUAGE_CODES else None


def _audio_time(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)) or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0 or number > 24 * 60 * 60:
        return None
    return number


def _normalize_video_frame(raw: bytes) -> bytes:
    """Validate and downscale one user-consented video frame before vision processing."""
    if not raw or len(raw) > 260_000:
        raise ValueError("The sampled video frame is empty or exceeds the size limit.")
    try:
        with Image.open(io.BytesIO(raw)) as opened:
            if opened.width <= 0 or opened.height <= 0 or opened.width * opened.height > 12_000_000:
                raise ValueError("The sampled video frame dimensions exceed the processing limit.")
            image = opened.convert("RGB")
            image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=78, optimize=True)
            image.close()
            normalized = output.getvalue()
            if not normalized or len(normalized) > 400_000:
                raise ValueError("The normalized video frame exceeds the processing limit.")
            return normalized
    except (OSError, ValueError) as exc:
        raise ValueError("The sampled video frame is not a valid image.") from exc


def _format_video_time(seconds: float) -> str:
    value = max(0, int(seconds))
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _visual_frame_text(raw: str, video_time_s: float) -> str:
    """Build a bounded, clearly qualified text record from a vision-model JSON response."""
    try:
        observation = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("The vision model returned malformed frame analysis.") from exc
    if not isinstance(observation, dict):
        raise ValueError("The vision model returned an invalid frame analysis.")
    parts = [
        "[VISUAL FRAME OBSERVATION — MODEL-GENERATED AND UNVERIFIED]",
        f"Video time estimate: {_format_video_time(video_time_s)}",
    ]
    for key, label in (
        ("frame_summary", "What is visible"),
        ("visible_text", "Visible text transcription candidate"),
        ("equations", "Equation candidates"),
        ("diagram_description", "Diagram or slide structure"),
        ("labels", "Labels"),
        ("relationships", "Relationships"),
        ("uncertainties", "Uncertainties"),
    ):
        value = observation.get(key)
        if isinstance(value, str):
            rendered = value.strip()
        elif isinstance(value, list):
            rendered = "; ".join(str(item).strip() for item in value if str(item).strip())
        elif isinstance(value, dict):
            rendered = json.dumps(value, ensure_ascii=False)
        else:
            rendered = ""
        if rendered:
            parts.append(f"{label}: {rendered[:1800]}")
    if len(parts) <= 2:
        raise ValueError("The vision model could not identify useful learning content in this frame.")
    parts.append("Review the original video frame before relying on handwriting, equations or labels.")
    return "\n".join(parts)[:9000]


async def _create_transcript_session(
    user_id: UUID,
    target_language: str,
    source_title: str | None,
    visual_consent: bool = False,
) -> UUID:
    async with SessionLocal() as db:
        row = VideoTranscriptSession(
            user_id=user_id,
            source_title=(source_title or "").strip()[:255] or None,
            source_language="auto",
            target_language=target_language,
            status="active",
            consent_version=(
                "live-audio-visual-v1" if visual_consent else TRANSCRIPT_CONSENT_VERSION
            ),
            visual_consent=visual_consent,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _save_transcript_segment(
    *,
    session_id: UUID,
    user_id: UUID,
    sequence_index: int,
    source_language: str,
    target_language: str,
    source_text: str,
    audio_start_s: float | None,
    audio_end_s: float | None,
    video_start_s: float | None = None,
    video_end_s: float | None = None,
    video_time_mapping: str | None = None,
) -> UUID:
    async with SessionLocal() as db:
        row = VideoTranscriptSegment(
            session_id=session_id,
            user_id=user_id,
            sequence_index=sequence_index,
            source_language=source_language,
            target_language=target_language,
            source_text=source_text[:12000],
            audio_start_s=audio_start_s,
            audio_end_s=audio_end_s if audio_end_s is None or audio_start_s is None or audio_end_s >= audio_start_s else None,
            video_start_s=video_start_s,
            video_end_s=video_end_s if video_end_s is None or video_start_s is None or video_end_s >= video_start_s else None,
            video_time_mapping=video_time_mapping if video_start_s is not None and video_end_s is not None else None,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _save_translated_segment(
    segment_id: UUID,
    user_id: UUID,
    translated_text: str,
) -> None:
    async with SessionLocal() as db:
        row = await db.scalar(
            select(VideoTranscriptSegment).where(
                VideoTranscriptSegment.id == segment_id,
                VideoTranscriptSegment.user_id == user_id,
            )
        )
        if row:
            row.translated_text = translated_text[:12000]
            await db.commit()


async def _finish_transcript_session(
    session_id: UUID,
    user_id: UUID,
    status: str,
    error_message: str | None = None,
) -> None:
    async with SessionLocal() as db:
        row = await db.scalar(
            select(VideoTranscriptSession).where(
                VideoTranscriptSession.id == session_id,
                VideoTranscriptSession.user_id == user_id,
            )
        )
        if row and row.status == "active":
            from datetime import datetime, timezone

            row.status = status
            row.error_message = error_message[:500] if error_message else None
            row.ended_at = datetime.now(timezone.utc)
            await db.commit()


@router.websocket("/live-translation")
async def live_translation(websocket: WebSocket):
    """Receive 16 kHz mono PCM16 frames and return translated speech and transcript status."""
    origin = websocket.headers.get("origin", "")
    if origin and not origin.startswith("chrome-extension://"):
        await websocket.close(code=4403, reason="This endpoint is reserved for the BharatVoice browser extension.")
        return

    token = _token_from_subprotocols(websocket.headers.get("sec-websocket-protocol", ""))
    if not token:
        await websocket.close(code=4401, reason="A browser extension token is required.")
        return

    try:
        claims = decode_access_token(token)
        if (
            claims.get("token_type") != "browser_extension"
            or claims.get("scope") != "live-translation"
        ):
            await websocket.close(code=4401, reason="The supplied token is not a live-translation token.")
            return
        user_id = UUID(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        await websocket.close(code=4401, reason="The browser extension token is invalid or expired.")
        return

    async with SessionLocal() as db:
        user = await db.scalar(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )
        if not user:
            await websocket.close(code=4401, reason="The account is unavailable.")
            return

    if not settings.sarvam_ready:
        await websocket.close(code=1013, reason="Live translation is not configured.")
        return

    await websocket.accept(subprotocol="bv-live-v1")
    send_lock = asyncio.Lock()

    async def send_event(payload: dict) -> None:
        async with send_lock:
            await websocket.send_json(payload)

    async def send_event_safely(payload: dict) -> None:
        try:
            await send_event(payload)
        except Exception:
            # The study session may still be finalizing after the popup/tab disconnects.
            pass

    provider = None
    transcript_session_id: UUID | None = None
    session_status = "interrupted"
    session_error: str | None = None
    translation_queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=12)
    visual_queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=3)
    media_clock_samples: list[dict] = []
    visual_consent = False

    try:
        config = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        if not isinstance(config, dict) or config.get("type") != "config":
            await send_event({"type": "error", "message": "Send a live translation configuration first."})
            await websocket.close(code=4400)
            return

        if config.get("audio_consent") is not True:
            await send_event({"type": "error", "message": "Explicit tab-audio processing consent is required."})
            await websocket.close(code=4403)
            return

        visual_consent = config.get("visual_consent") is True
        target_language = str(config.get("target_language") or "bn").lower().split("-", 1)[0]
        if target_language not in TARGET_LANGUAGES or target_language not in TTS_LANGUAGES:
            await send_event({"type": "error", "message": "Choose a supported Indian-language TTS target."})
            await websocket.close(code=4400)
            return

        source_title = config.get("source_title")
        if not isinstance(source_title, str):
            source_title = None
        transcript_session_id = await _create_transcript_session(
            user_id,
            target_language,
            source_title,
            visual_consent=visual_consent,
        )

        speaker_client = SarvamClient()
        provider = await websockets.connect(
            _provider_realtime_url(),
            additional_headers={"api-subscription-key": settings.sarvam_api_key or ""},
            ping_interval=20,
            ping_timeout=20,
            max_size=2 * 1024 * 1024,
            open_timeout=20,
        )
        await send_event({
            "type": "ready",
            "target_language": target_language,
            "transcript_session_id": str(transcript_session_id),
            "message": (
                "Live translation and optional visual frame analysis are connected. "
                "Transcript segments and text-only frame observations are saved."
                if visual_consent
                else "Live translation is connected. Transcript segments are saved; sampled video-time estimates appear when the player clock is available."
            ),
        })

        async def send_audio_to_provider() -> str:
            visual_frames_received = 0
            last_visual_frame_at = 0.0
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    try:
                        await provider.send(json.dumps({"event": "end"}))
                    except Exception:
                        pass
                    return "disconnected"
                if message.get("bytes") is not None:
                    audio = message["bytes"]
                    if not audio:
                        continue
                    if len(audio) > MAX_AUDIO_FRAME_BYTES:
                        await send_event({
                            "type": "error",
                            "message": "Audio frame exceeded the 500 ms provider limit.",
                        })
                        continue
                    await provider.send(json.dumps({
                        "event": "audio_input",
                        "audio": base64.b64encode(audio).decode("ascii"),
                    }))
                    continue
                raw_text = message.get("text")
                if raw_text:
                    try:
                        control = json.loads(raw_text)
                    except json.JSONDecodeError:
                        continue
                    if control.get("type") == "media_clock":
                        sample = normalize_media_clock_sample(control)
                        if sample is not None:
                            media_clock_samples.append(sample)
                            if len(media_clock_samples) > MAX_MEDIA_CLOCK_SAMPLES:
                                del media_clock_samples[: len(media_clock_samples) - MAX_MEDIA_CLOCK_SAMPLES]
                        continue
                    if control.get("type") == "video_frame":
                        if not visual_consent:
                            await send_event({
                                "type": "translation.warning",
                                "message": "A visual frame was ignored because visual-processing consent was not enabled.",
                            })
                            continue
                        if visual_frames_received >= MAX_VIDEO_FRAME_COUNT:
                            continue
                        now_monotonic = asyncio.get_running_loop().time()
                        if now_monotonic - last_visual_frame_at < 10.0:
                            continue
                        encoded = control.get("image_base64")
                        video_time_s = _audio_time(control.get("video_time_s"))
                        timeline_epoch = control.get("timeline_epoch")
                        if (
                            not isinstance(encoded, str)
                            or not encoded
                            or len(encoded) > MAX_VIDEO_FRAME_BASE64_CHARS
                            or video_time_s is None
                            or isinstance(timeline_epoch, bool)
                            or not isinstance(timeline_epoch, int)
                            or timeline_epoch < 0
                        ):
                            continue
                        try:
                            image_bytes = base64.b64decode(encoded, validate=True)
                            if not image_bytes or len(image_bytes) > 260_000:
                                continue
                            visual_queue.put_nowait({
                                "image": image_bytes,
                                "video_time_s": video_time_s,
                                "timeline_epoch": timeline_epoch,
                            })
                            visual_frames_received += 1
                            last_visual_frame_at = now_monotonic
                        except (binascii.Error, ValueError, asyncio.QueueFull):
                            if visual_queue.full():
                                await send_event({
                                    "type": "translation.warning",
                                    "message": "Visual analysis is busy; a sampled frame was skipped. Audio translation is unaffected.",
                                })
                        continue
                    if control.get("type") == "stop":
                        await provider.send(json.dumps({"event": "end"}))
                        return "stopped"
                    if control.get("type") == "ping":
                        await provider.send(json.dumps({"event": "ping"}))

        async def read_provider_events() -> str:
            sequence_index = 0
            transcript_characters = 0
            async for raw in provider:
                try:
                    event = json.loads(raw)
                except (TypeError, json.JSONDecodeError):
                    continue
                event_type = event.get("event")
                if event_type == "transcript.partial":
                    await send_event({
                        "type": "transcript.partial",
                        "text": event.get("text", ""),
                    })
                elif event_type == "transcript.final":
                    text = str(event.get("text") or "").strip()
                    if not text:
                        continue
                    if (
                        sequence_index >= MAX_TRANSCRIPT_SEGMENTS
                        or transcript_characters + len(text) > MAX_TRANSCRIPT_CHARACTERS
                    ):
                        await send_event({
                            "type": "translation.warning",
                            "message": "This live session reached its transcript safety limit. Stop and start a new session to continue saving notes.",
                        })
                        try:
                            await provider.send(json.dumps({"event": "end"}))
                        except Exception:
                            pass
                        return "segment_limit"
                    language = _short_language(event.get("language"))
                    start_s = _audio_time(event.get("start_s"))
                    end_s = _audio_time(event.get("end_s"))
                    mapped_video_range = map_audio_range_to_video_time(
                        media_clock_samples,
                        start_s,
                        end_s,
                    )
                    video_start_s = mapped_video_range[0] if mapped_video_range else None
                    video_end_s = mapped_video_range[1] if mapped_video_range else None
                    video_time_mapping = mapped_video_range[2] if mapped_video_range else None
                    segment_id = await _save_transcript_segment(
                        session_id=transcript_session_id,
                        user_id=user_id,
                        sequence_index=sequence_index,
                        source_language=language or "und",
                        target_language=target_language,
                        source_text=text,
                        audio_start_s=start_s,
                        audio_end_s=end_s,
                        video_start_s=video_start_s,
                        video_end_s=video_end_s,
                        video_time_mapping=video_time_mapping,
                    )
                    sequence_index += 1
                    transcript_characters += len(text)

                    if not language:
                        await send_event({
                            "type": "translation.warning",
                            "source_text": text,
                            "segment_id": str(segment_id),
                            "message": "The spoken language could not be identified reliably. The original transcript was saved without translation.",
                        })
                        continue
                    try:
                        translation_queue.put_nowait({
                            "segment_id": segment_id,
                            "source_text": text,
                            "source_language": language,
                            "start_s": start_s,
                            "end_s": end_s,
                            "video_start_s": video_start_s,
                            "video_end_s": video_end_s,
                            "video_time_mapping": video_time_mapping,
                        })
                    except asyncio.QueueFull:
                        await send_event({
                            "type": "translation.warning",
                            "segment_id": str(segment_id),
                            "message": "The speech queue is full. The original transcript was saved; pause the video briefly to let translation catch up.",
                        })
                elif event_type == "error":
                    logger.warning(
                        "live_translation_upstream_error",
                        event_type=str(event_type),
                        fatal=bool(event.get("is_fatal")),
                    )
                    await send_event({
                        "type": "provider.error",
                        "message": "Speech recognition reported an error. Please continue or restart the live session if this continues.",
                        "fatal": bool(event.get("is_fatal")),
                    })
                    if event.get("is_fatal"):
                        return "fatal"
                elif event_type == "session.end":
                    await send_event({"type": "session.ended"})
                    return "ended"
            return "closed"

        async def translate_and_speak() -> None:
            while True:
                item = await translation_queue.get()
                if item is None:
                    return
                source_text = item["source_text"]
                source_language = item["source_language"]
                try:
                    translated_text = (
                        source_text
                        if source_language == target_language
                        else await speaker_client.translate(
                            source_text,
                            source_language,
                            target_language,
                        )
                    )
                    await _save_translated_segment(
                        item["segment_id"],
                        user_id,
                        translated_text,
                    )
                    audio = await speaker_client.text_to_speech(translated_text, target_language)
                    await send_event({
                        "type": "translation.final",
                        "segment_id": str(item["segment_id"]),
                        "source_text": source_text,
                        "translated_text": translated_text,
                        "source_language": source_language,
                        "target_language": target_language,
                        "start_s": item.get("start_s"),
                        "end_s": item.get("end_s"),
                        "video_start_s": item.get("video_start_s"),
                        "video_end_s": item.get("video_end_s"),
                        "video_time_mapping": item.get("video_time_mapping"),
                        "audio_wav": base64.b64encode(audio).decode("ascii"),
                    })
                except (SarvamNotConfigured, SarvamProviderError) as exc:
                    await send_event({
                        "type": "translation.error",
                        "segment_id": str(item["segment_id"]),
                        "message": "This transcript segment could not be processed. Please continue or restart the session.",
                    })
                except WebSocketDisconnect:
                    return
                except Exception:
                    await send_event({
                        "type": "translation.error",
                        "segment_id": str(item["segment_id"]),
                        "message": "This segment could not be translated. Its original transcript was saved.",
                    })

        async def analyze_visual_frames() -> None:
            frame_sequence = 0
            while True:
                item = await visual_queue.get()
                try:
                    if item is None:
                        return
                    try:
                        image = await asyncio.to_thread(_normalize_video_frame, item["image"])
                        prompt = (
                            "Analyse this sampled frame from an educational video. It is one frame, "
                            "not the complete lecture. Report only content clearly visible in this image. "
                            "Transcribe slide text and readable handwriting conservatively; preserve symbols, "
                            "line order, signs, exponents and subscripts. Never guess missing words or formula "
                            "symbols. For diagrams, describe visible blocks, arrows, labels and relationships "
                            "without inferring hidden steps. Separate visible text from interpretation and list "
                            "uncertainties. Return JSON only with keys: frame_summary, visible_text, equations, "
                            "diagram_description, labels, relationships, uncertainties. Keep each field concise. "
                            "Mark uncertain handwriting or mathematical notation explicitly.\n"
                            f"Approximate player time: {_format_video_time(item['video_time_s'])}"
                        )
                        raw = await speaker_client.image_chat_completion(
                            image,
                            prompt,
                            model=settings.sarvam_vision_model,
                            max_tokens=900,
                        )
                        visual_text = _visual_frame_text(raw, item["video_time_s"])
                        await _save_transcript_segment(
                            session_id=transcript_session_id,
                            user_id=user_id,
                            sequence_index=VIDEO_FRAME_SEQUENCE_BASE + frame_sequence,
                            source_language="visual",
                            target_language=target_language,
                            source_text=visual_text,
                            audio_start_s=None,
                            audio_end_s=None,
                            video_start_s=item["video_time_s"],
                            video_end_s=item["video_time_s"],
                            video_time_mapping="frame-observation",
                        )
                        frame_sequence += 1
                        await send_event_safely({
                            "type": "visual.frame.saved",
                            "video_time_s": item["video_time_s"],
                            "message": f"Visual notes saved for approximately {_format_video_time(item['video_time_s'])}.",
                        })
                    except (SarvamNotConfigured, SarvamProviderError, ValueError) as exc:
                        await send_event_safely({
                            "type": "translation.warning",
                            "message": "A sampled frame could not be analysed. The transcript session can continue.",
                        })
                    except Exception:
                        await send_event_safely({
                            "type": "translation.warning",
                            "message": "A sampled frame could not be analysed. Audio translation is continuing.",
                        })
                finally:
                    visual_queue.task_done()

        audio_task = asyncio.create_task(send_audio_to_provider())
        provider_task = asyncio.create_task(read_provider_events())
        translation_task = asyncio.create_task(translate_and_speak())
        visual_task = asyncio.create_task(analyze_visual_frames())
        try:
            done, _ = await asyncio.wait(
                {audio_task, provider_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if audio_task in done:
                audio_reason = await audio_task
                if audio_reason in {"stopped", "disconnected"}:
                    try:
                        provider_reason = await asyncio.wait_for(provider_task, timeout=20)
                    except asyncio.TimeoutError:
                        provider_reason = "timeout"
                else:
                    provider_reason = await provider_task
            else:
                provider_reason = await provider_task

            if provider_reason == "ended":
                session_status = "completed"
            elif provider_reason == "fatal":
                session_status = "failed"
                session_error = "The speech-recognition provider ended the session after a fatal error."
            elif provider_reason == "segment_limit":
                session_status = "interrupted"
                session_error = "The session reached its transcript segment or character safety limit."
            else:
                session_status = "interrupted"
                session_error = "The live connection ended before the provider confirmed a complete transcript."
        finally:
            for task in (audio_task, provider_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(audio_task, provider_task, return_exceptions=True)
            await translation_queue.put(None)
            await translation_task
            await visual_queue.put(None)
            await visual_task

    except WebSocketDisconnect:
        session_status = "interrupted"
        session_error = "The browser tab or extension disconnected."
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        logger.warning("live_translation_provider_failed", error_type=type(exc).__name__)
        session_status = "failed"
        session_error = "The live translation provider is temporarily unavailable."
        try:
            await send_event({"type": "error", "message": session_error})
        except Exception:
            pass
    except Exception:
        session_status = "failed"
        session_error = "The live translation session ended unexpectedly."
        try:
            await send_event({"type": "error", "message": session_error})
        except Exception:
            pass
    finally:
        if transcript_session_id is not None:
            try:
                await _finish_transcript_session(
                    transcript_session_id,
                    user_id,
                    session_status,
                    session_error,
                )
            except Exception:
                pass
        if provider is not None:
            try:
                await provider.close()
            except Exception:
                pass
        try:
            await websocket.close()
        except Exception:
            pass
