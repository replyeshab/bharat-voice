"""Authenticated WebSocket relay for Chrome-tab live translation."""

from __future__ import annotations

import asyncio
import base64
import json
from urllib.parse import urlencode, urlsplit, urlunsplit
from uuid import UUID

import jwt
import websockets
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models.entities import User
from app.services.sarvam import (
    LANGUAGE_CODES,
    TTS_LANGUAGES,
    SarvamClient,
    SarvamNotConfigured,
    SarvamProviderError,
)

router = APIRouter(prefix="/ai", tags=["live translation"])

TARGET_LANGUAGES = {"en", "bn", "hi", "ta", "te", "mr", "gu", "kn", "ml", "or", "pa"}
MAX_AUDIO_FRAME_BYTES = 16_000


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


@router.websocket("/live-translation")
async def live_translation(websocket: WebSocket):
    """Receive 16 kHz mono PCM16 frames, then stream translated speech back."""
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

    provider = None
    translation_queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=12)
    try:
        config = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        if not isinstance(config, dict) or config.get("type") != "config":
            await send_event({"type": "error", "message": "Send a live translation configuration first."})
            await websocket.close(code=4400)
            return

        target_language = str(config.get("target_language") or "bn").lower().split("-", 1)[0]
        if target_language not in TARGET_LANGUAGES or target_language not in TTS_LANGUAGES:
            await send_event({"type": "error", "message": "Choose a supported Indian-language TTS target."})
            await websocket.close(code=4400)
            return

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
            "message": "Live translation is connected. Original tab audio is muted while translated speech plays.",
        })

        async def send_audio_to_provider() -> None:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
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
                    if control.get("type") == "stop":
                        await provider.send(json.dumps({"event": "end"}))
                        return
                    if control.get("type") == "ping":
                        await provider.send(json.dumps({"event": "ping"}))

        async def read_provider_events() -> None:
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
                    language = _short_language(event.get("language"))
                    if not language:
                        await send_event({
                            "type": "translation.warning",
                            "source_text": text,
                            "message": "The spoken language could not be identified reliably.",
                        })
                        continue
                    try:
                        translation_queue.put_nowait({
                            "source_text": text,
                            "source_language": language,
                            "start_s": event.get("start_s"),
                            "end_s": event.get("end_s"),
                        })
                    except asyncio.QueueFull:
                        await send_event({
                            "type": "translation.warning",
                            "message": "The speech queue is full. Pause the video briefly to let translation catch up.",
                        })
                elif event_type == "error":
                    await send_event({
                        "type": "provider.error",
                        "message": str(event.get("message") or "Speech recognition reported an error.")[:240],
                        "fatal": bool(event.get("is_fatal")),
                    })
                    if event.get("is_fatal"):
                        return
                elif event_type == "session.end":
                    await send_event({"type": "session.ended"})
                    return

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
                    audio = await speaker_client.text_to_speech(translated_text, target_language)
                    await send_event({
                        "type": "translation.final",
                        "source_text": source_text,
                        "translated_text": translated_text,
                        "source_language": source_language,
                        "target_language": target_language,
                        "start_s": item.get("start_s"),
                        "end_s": item.get("end_s"),
                        "audio_wav": base64.b64encode(audio).decode("ascii"),
                    })
                except (SarvamNotConfigured, SarvamProviderError) as exc:
                    await send_event({
                        "type": "translation.error",
                        "message": str(exc)[:240],
                    })
                except WebSocketDisconnect:
                    return

        audio_task = asyncio.create_task(send_audio_to_provider())
        provider_task = asyncio.create_task(read_provider_events())
        translation_task = asyncio.create_task(translate_and_speak())
        try:
            done, pending = await asyncio.wait(
                {audio_task, provider_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                if not task.cancelled():
                    error = task.exception()
                    if error:
                        raise error
        finally:
            for task in (audio_task, provider_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(audio_task, provider_task, return_exceptions=True)
            await translation_queue.put(None)
            await translation_task

    except WebSocketDisconnect:
        pass
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        try:
            await send_event({"type": "error", "message": str(exc)[:240]})
        except Exception:
            pass
    except Exception:
        try:
            await send_event({"type": "error", "message": "The live translation session ended unexpectedly."})
        except Exception:
            pass
    finally:
        if provider is not None:
            await provider.close()
        try:
            await websocket.close()
        except Exception:
            pass
