"""Google Gemini speech adapter for multilingual audio transcription and TTS.

Gemini audio understanding is a general-purpose audio model, not a dedicated
ASR benchmark replacement. Keep it optional and let users compare it with
Sarvam Saaras before treating low-resource-language transcripts as reliable.
"""
import asyncio
import base64
import io
import json
import re
import wave
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings


class GoogleGeminiNotConfigured(RuntimeError):
    """Raised when Vertex/Gemini project credentials are not configured."""


class GoogleGeminiProviderError(RuntimeError):
    """Raised when Gemini rejects a speech request or returns malformed output."""


MODEL_AUDIO_UNDERSTANDING = "gemini-3.8-flash"
MODEL_TEXT_TO_SPEECH = "gemini-3.8-flash-tts"
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
SUPPORTED_AUDIO_MIME_TYPES = {
    "audio/aac", "audio/flac", "audio/mp3", "audio/m4a", "audio/mpeg",
    "audio/mpga", "audio/mp4", "audio/ogg", "audio/pcm", "audio/wav",
    "audio/webm",
}


# A deliberately small normalization table for language codes Gemini may return.
# This is not a claim that Gemini audio transcription has been independently
# evaluated for every language listed here.
LANGUAGE_ALIASES = {
    "assamese": "as", "bengali": "bn", "bangla": "bn",
    "english": "en", "gujarati": "gu", "hindi": "hi",
    "kannada": "kn", "malayalam": "ml", "manipuri": "mni",
    "meiteilon": "mni", "marathi": "mr", "nepali": "ne",
    "odia": "or", "oriya": "or", "punjabi": "pa",
    "tamil": "ta", "telugu": "te", "urdu": "ur",
}


class GoogleGeminiSpeechClient:
    def __init__(self) -> None:
        self.project_id = settings.google_cloud_project_id
        self.location = settings.google_cloud_location or "global"
        if not self.project_id:
            raise GoogleGeminiNotConfigured(
                "Google Gemini speech requires GOOGLE_CLOUD_PROJECT_ID and "
                "Application Default Credentials (GOOGLE_APPLICATION_CREDENTIALS) on the backend."
            )

    @staticmethod
    def _access_token() -> str:
        try:
            import google.auth
            from google.auth.transport.requests import Request

            credentials, _ = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
            if not credentials.valid:
                credentials.refresh(Request())
            if not credentials.token:
                raise GoogleGeminiNotConfigured("Google Cloud did not provide an access token.")
            return credentials.token
        except GoogleGeminiNotConfigured:
            raise
        except Exception as exc:
            raise GoogleGeminiNotConfigured(
                "Google Gemini could not obtain Application Default Credentials. "
                "Configure a service-account secret file and GOOGLE_APPLICATION_CREDENTIALS."
            ) from exc

    async def _generate(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
        token = await asyncio.to_thread(self._access_token)
        project = quote(self.project_id, safe="")
        location = quote(self.location, safe="")
        endpoint = (
            "https://aiplatform.googleapis.com/v1/"
            f"projects/{project}/locations/{location}/publishers/google/models/{model}:generateContent"
        )
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(150.0, connect=15.0)
            ) as client:
                response = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
                result = response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            detail = ""
            try:
                body = exc.response.json()
                error = body.get("error", {}) if isinstance(body, dict) else {}
                if isinstance(error, dict):
                    detail = str(error.get("message") or "")[:320]
            except (ValueError, AttributeError):
                pass
            message = (
                "Google Gemini rejected the credentials or the project does not have Vertex AI access."
                if status_code in {401, 403}
                else "Google Gemini speech quota or billing limit was reached."
                if status_code in {402, 429}
                else f"Google Gemini returned HTTP {status_code} while processing speech."
            )
            if detail:
                message = f"{message} Provider detail: {detail}"
            raise GoogleGeminiProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GoogleGeminiProviderError(
                "Could not reach Google Gemini. Check backend network access and Vertex AI status."
            ) from exc
        if not isinstance(result, dict):
            raise GoogleGeminiProviderError("Google Gemini returned an invalid response.")
        return result

    @staticmethod
    def _candidate_parts(response: dict[str, Any]) -> list[dict[str, Any]]:
        candidates = response.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise GoogleGeminiProviderError("Google Gemini returned no speech result.")
        content = candidates[0].get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else []
        if not isinstance(parts, list):
            raise GoogleGeminiProviderError("Google Gemini returned malformed speech content.")
        return [part for part in parts if isinstance(part, dict)]

    @staticmethod
    def _normalise_language(code: Any, name: Any) -> str:
        raw = str(code or "").strip().lower().replace("_", "-")
        if raw in {"mni-mtei", "mni-mtei-in"}:
            return "mni"
        short = raw.split("-", 1)[0]
        if short in {
            "as", "bn", "en", "gu", "hi", "kn", "ml", "mni", "mr",
            "ne", "or", "pa", "ta", "te", "ur",
        }:
            return short
        normalized_name = re.sub(r"[^a-z]+", "", str(name or "").lower())
        return LANGUAGE_ALIASES.get(normalized_name, "unknown")

    @staticmethod
    def _normalise_audio_mime(content_type: str) -> str:
        mime_type = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
        if mime_type not in SUPPORTED_AUDIO_MIME_TYPES:
            raise GoogleGeminiProviderError(
                f"Google Gemini does not accept the audio format '{mime_type}'. "
                "Use WebM, WAV, MP3, MP4/M4A, OGG, AAC or FLAC audio."
            )
        return mime_type

    async def speech_to_text(
        self,
        filename: str,
        content_type: str,
        audio: bytes,
        language_code: str = "unknown",
    ) -> dict[str, Any]:
        if not audio:
            raise GoogleGeminiProviderError("Audio file is empty.")
        mime_type = self._normalise_audio_mime(content_type)
        requested = (language_code or "unknown").strip().lower()
        language_hint = ""
        if requested not in {"", "unknown", "auto"}:
            language_hint = (
                f"The user selected {requested} as the expected spoken language. "
                "Use it as a hint, but report a different language if the audio clearly uses one. "
            )
        prompt = (
            "Transcribe the attached audio verbatim in the language that is actually spoken. "
            "Preserve the original language and writing system; do not translate, summarize, "
            "rewrite, or fill in words that are not audible. Identify the predominant language. "
            f"{language_hint}"
            "Return only a JSON object with exactly these keys: transcript, language_code, language_name. "
            "Use a short ISO language code where possible. For Meiteilon/Manipuri use "
            "'mni' or 'mni-Mtei'. For Assamese use 'as', Bengali 'bn', English 'en', Gujarati 'gu', "
            "Hindi 'hi', Kannada 'kn', Malayalam 'ml', Marathi 'mr', Nepali 'ne', Odia 'or', "
            "Punjabi 'pa', Tamil 'ta', Telugu 'te', and Urdu 'ur'. "
            "If the language cannot be identified, use 'unknown'. "
            "Do not invent a language code or claim certainty when the audio is unclear."
        )
        result = await self._generate(
            MODEL_AUDIO_UNDERSTANDING,
            {
                "contents": [{
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": base64.b64encode(audio).decode("ascii"),
                            }
                        },
                    ],
                }],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.0,
                    "maxOutputTokens": 1400,
                },
            },
        )
        text_parts = [
            str(part.get("text", ""))
            for part in self._candidate_parts(result)
            if isinstance(part.get("text"), str)
        ]
        raw_text = "\n".join(text_parts).strip()
        if not raw_text:
            raise GoogleGeminiProviderError("Google Gemini returned no transcript text.")
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise GoogleGeminiProviderError(
                "Google Gemini did not return the expected transcription JSON."
            ) from exc
        if not isinstance(parsed, dict):
            raise GoogleGeminiProviderError("Google Gemini returned an invalid transcription object.")
        transcript = parsed.get("transcript")
        if not isinstance(transcript, str) or not transcript.strip():
            raise GoogleGeminiProviderError("Google Gemini did not detect a readable transcript.")
        detected = self._normalise_language(
            parsed.get("language_code"), parsed.get("language_name")
        )
        return {
            "transcript": transcript.strip(),
            "language_code": detected,
            "language_probability": None,
            "provider": "Google Gemini 3.8 Flash · experimental audio transcription",
            "mode": "transcribe",
        }

    @staticmethod
    def _split_text(text: str, limit: int = 3200) -> list[str]:
        remaining = text.strip()
        chunks: list[str] = []
        while remaining:
            if len(remaining) <= limit:
                chunks.append(remaining)
                break
            cut = remaining.rfind("\n", 0, limit)
            if cut < limit // 2:
                cut = remaining.rfind(" ", 0, limit)
            if cut < limit // 2:
                cut = limit
            piece = remaining[:cut].strip()
            if piece:
                chunks.append(piece)
            remaining = remaining[cut:].strip()
        return chunks

    async def text_to_speech(self, text: str) -> bytes:
        cleaned = text.strip()
        if not cleaned:
            raise GoogleGeminiProviderError("There is no text to read aloud.")
        chunks = self._split_text(cleaned)
        audio_chunks: list[bytes] = []
        for chunk in chunks:
            result = await self._generate(
                MODEL_TEXT_TO_SPEECH,
                {
                    "contents": [{
                        "role": "user",
                        "parts": [{
                            "text": (
                                "Read the following text exactly as written, in the language it is "
                                "written. Do not translate, paraphrase, summarize, add an introduction, "
                                "or omit any words. Use a clear, natural speaking style.\n\n"
                                f"<text>\n{chunk}\n</text>"
                            )
                        }],
                    }],
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {"voiceConfig": {"voice": "Kore"}},
                    },
                },
            )
            audio_data = None
            for part in self._candidate_parts(result):
                inline = part.get("inlineData") or part.get("inline_data")
                if isinstance(inline, dict) and isinstance(inline.get("data"), str):
                    try:
                        audio_data = base64.b64decode(inline["data"], validate=True)
                    except ValueError as exc:
                        raise GoogleGeminiProviderError(
                            "Google Gemini returned invalid base64 audio."
                        ) from exc
                    break
            if not audio_data:
                raise GoogleGeminiProviderError("Google Gemini returned no audio data.")
            audio_chunks.append(audio_data)
        return self._merge_wav_chunks(audio_chunks)

    @staticmethod
    def _merge_wav_chunks(chunks: list[bytes]) -> bytes:
        frames: list[bytes] = []
        expected: tuple[Any, ...] | None = None
        for index, chunk in enumerate(chunks):
            try:
                with wave.open(io.BytesIO(chunk), "rb") as audio:
                    params = audio.getparams()
                    signature = (
                        params.nchannels, params.sampwidth, params.framerate,
                        params.comptype, params.compname,
                    )
                    if expected is None:
                        expected = signature
                    elif signature != expected:
                        raise GoogleGeminiProviderError(
                            "Google Gemini returned incompatible WAV audio formats across text chunks."
                        )
                    frames.append(audio.readframes(audio.getnframes()))
            except (wave.Error, EOFError) as exc:
                raise GoogleGeminiProviderError(
                    f"Google Gemini returned an invalid WAV audio chunk ({index + 1})."
                ) from exc

        output = io.BytesIO()
        try:
            with wave.open(output, "wb") as merged:
                assert expected is not None
                channels, sample_width, sample_rate, compression, compression_name = expected
                merged.setnchannels(channels)
                merged.setsampwidth(sample_width)
                merged.setframerate(sample_rate)
                merged.setcomptype(compression, compression_name)
                for frames_data in frames:
                    merged.writeframes(frames_data)
        except (wave.Error, OSError) as exc:
            raise GoogleGeminiProviderError("Could not merge Google Gemini audio chunks.") from exc
        return output.getvalue()
