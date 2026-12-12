import base64
import io
import re
import wave
from typing import Any

import httpx

from app.core.config import settings


class SarvamNotConfigured(RuntimeError):
    pass


class SarvamProviderError(RuntimeError):
    pass


class SarvamUnsupportedLanguage(SarvamProviderError):
    """Sarvam is available, but Bulbul does not list the requested language."""


# Internal app language codes -> Sarvam BCP-47 codes.
LANGUAGE_CODES: dict[str, str] = {
    "en": "en-IN", "bn": "bn-IN", "hi": "hi-IN", "as": "as-IN",
    "or": "od-IN", "od": "od-IN", "ta": "ta-IN", "te": "te-IN",
    "brx": "brx-IN", "sat": "sat-IN", "gu": "gu-IN", "kn": "kn-IN",
    "ml": "ml-IN", "mr": "mr-IN", "pa": "pa-IN", "doi": "doi-IN",
    "kok": "kok-IN", "ks": "ks-IN", "mai": "mai-IN", "mni": "mni-IN",
    "ne": "ne-IN", "sa": "sa-IN", "sd": "sd-IN", "ur": "ur-IN",
}

TRANSLATION_LANGUAGES = set(LANGUAGE_CODES)
# Saaras v4 documents 22 scheduled Indian languages plus English. This includes Northeast languages
# Assamese, Manipuri and Bodo, as well as Santali. Provider quality still needs real-audio evaluation.
SPEECH_LANGUAGES = set(LANGUAGE_CODES)
# Bulbul v3 documents 11 language codes; `or` is retained as an app alias for `od`.
TTS_LANGUAGES = {"en", "bn", "hi", "gu", "kn", "ml", "mr", "or", "od", "pa", "ta", "te"}
# Bulbul v3 speaker recommendations differ by language; avoid sending the default
# Hindi voice for every script.
TTS_SPEAKERS = {
    "en": "ishita",
    "hi": "priya",
    "bn": "roopa",
    "ta": "ishita",
    "te": "priya",
    "kn": "ishita",
    "ml": "pooja",
    "mr": "priya",
    "gu": "priya",
    "pa": "roopa",
    "or": "ritu",
    "od": "ritu",
}
SUMMARY_LANGUAGE_NAMES = {
    "en": "English", "hi": "Hindi", "bn": "Bengali", "mr": "Marathi",
    "te": "Telugu", "ta": "Tamil", "gu": "Gujarati", "kn": "Kannada",
    "ml": "Malayalam", "or": "Odia", "od": "Odia", "pa": "Punjabi",
    "as": "Assamese", "brx": "Bodo", "sat": "Santali", "doi": "Dogri",
    "kok": "Konkani", "ks": "Kashmiri", "mai": "Maithili", "mni": "Manipuri",
    "ne": "Nepali", "sa": "Sanskrit", "sd": "Sindhi", "ur": "Urdu",
}
# Text-LID is a separate service from Saaras audio-language detection. Keep its
# narrower documented set; Saaras v4 itself accepts every code in SPEECH_LANGUAGES.
DETECTION_LANGUAGES = {"en", "hi", "bn", "gu", "kn", "ml", "mr", "or", "od", "pa", "ta", "te"}


_DELIMITED_MATH_RE = re.compile(
    r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|"
    r"(?<!\\)\$(?=[^$\n]*[=+*/^_{}\\<>])[^\n$]+?\$"
)


def _mask_delimited_math(text: str) -> tuple[str, dict[str, str]]:
    """Protect explicitly delimited LaTeX spans from machine translation."""
    protected: dict[str, str] = {}

    def replace(match: re.Match[str]) -> str:
        token = f"BVXMATHSPAN{len(protected):04d}QXZ"
        protected[token] = match.group(0)
        return token

    return _DELIMITED_MATH_RE.sub(replace, text), protected


def _restore_delimited_math(text: str, protected: dict[str, str]) -> str:
    """Restore every protected expression, failing closed if translation changed a token."""
    restored = text
    for token, expression in protected.items():
        count = restored.count(token)
        if count != 1:
            raise SarvamProviderError(
                "The translation model altered a protected mathematical expression. "
                "The translation was stopped to avoid corrupting the equation."
            )
        restored = restored.replace(token, expression)
    return restored


class SarvamClient:
    def __init__(self) -> None:
        if not settings.sarvam_api_key:
            raise SarvamNotConfigured("SARVAM_API_KEY is not configured on the backend")
        self.base_url = settings.sarvam_api_base_url.rstrip("/")
        self.headers = {"api-subscription-key": settings.sarvam_api_key}

    async def _post_json(self, path: str, payload: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(timeout, connect=10.0),
            ) as client:
                response = await client.post(path, headers=self.headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            try:
                body = exc.response.json()
                detail = body.get("error") or body.get("message") or body.get("detail") or ""
                if isinstance(detail, dict):
                    detail = detail.get("message") or detail.get("code") or ""
                detail = str(detail)[:240]
            except ValueError:
                detail = ""
            if status_code in {401, 403}:
                message = "Sarvam rejected the API key or the key is not enabled for this model. Check SARVAM_API_KEY and your Sarvam dashboard."
            elif status_code == 422:
                message = "Sarvam rejected the translation request. Check the selected source/target languages and text length."
            elif status_code == 429:
                message = "Sarvam rate limit or account quota was reached. Wait and try again or check your plan."
            else:
                message = f"Sarvam returned HTTP {status_code} while processing the request."
            if detail:
                message = f"{message} Provider detail: {detail}"
            raise SarvamProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamProviderError(
                "Could not reach Sarvam. Check Render network access and the provider status."
            ) from exc
        if not isinstance(data, dict):
            raise SarvamProviderError("Sarvam returned an unexpected response")
        return data

    @staticmethod
    def normalize_language(code: str) -> str:
        normalized = code.strip().lower().replace("_", "-")
        if normalized in LANGUAGE_CODES:
            return normalized
        short_code = normalized.split("-", 1)[0]
        if short_code in LANGUAGE_CODES:
            return short_code
        raise SarvamProviderError(f"Language '{code}' is not configured in the Sarvam language map")

    @staticmethod
    def _split_text(text: str, limit: int = 1900) -> list[str]:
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
            chunk = remaining[:cut].strip()
            if chunk:
                chunks.append(chunk)
            remaining = remaining[cut:].strip()
        return chunks

    async def translate(self, text: str, source_language: str, target_language: str) -> str:
        source = self.normalize_language(source_language)
        target = self.normalize_language(target_language)
        protected_text, protected_math = _mask_delimited_math(text)
        pieces = self._split_text(protected_text)
        translated: list[str] = []
        for piece in pieces:
            data = await self._post_json(
                "/translate",
                {
                    "input": piece,
                    "source_language_code": LANGUAGE_CODES[source],
                    "target_language_code": LANGUAGE_CODES[target],
                    "model": "sarvam-translate:v1",
                    "mode": "formal",
                },
            )
            result = data.get("translated_text")
            if not isinstance(result, str) or not result.strip():
                raise SarvamProviderError("Sarvam Translate did not return translated text")
            translated.append(result.strip())
        combined = "\n".join(translated)
        return _restore_delimited_math(combined, protected_math)

    async def detect_language(self, text: str) -> tuple[str, None] | None:
        sample = text.strip()[:1000]
        if not sample:
            return None
        data = await self._post_json("/text-lid", {"input": sample})
        code = data.get("language_code")
        if not isinstance(code, str) or not code:
            return None
        short_code = code.split("-", 1)[0].lower()
        return (short_code, None) if short_code in DETECTION_LANGUAGES else None

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int = 650,
        temperature: float = 0.35,
        timeout: float = 90.0,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        selected_model = model or settings.sarvam_chat_model
        payload: dict[str, Any] = {
            "model": selected_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max(64, min(max_tokens, 3000)),
        }
        if response_format is not None:
            payload["response_format"] = response_format
        # The conversations variant is optimized for spoken dialogue and runs
        # with reasoning disabled; the flagship 105B accepts explicit null.
        if selected_model == "sarvam-105b":
            payload["reasoning_effort"] = None
        data = await self._post_json(
            "/v1/chat/completions",
            payload,
            timeout=timeout,
        )
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SarvamProviderError("Sarvam Chat Completion did not return message content") from exc
        if not isinstance(content, str) or not content.strip():
            raise SarvamProviderError("Sarvam Chat Completion returned an empty response")
        return content.strip()

    async def image_chat_completion(
        self,
        image: bytes,
        prompt: str,
        *,
        model: str | None = None,
        max_tokens: int = 900,
        timeout: float = 90.0,
    ) -> str:
        """Ask an image-capable V2 model about one bounded document crop."""
        if not image:
            raise SarvamProviderError("The visual region image is empty.")
        selected_model = model or settings.sarvam_vision_model
        image_data = "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")
        payload: dict[str, Any] = {
            "model": selected_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_data}},
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": max(64, min(max_tokens, 1600)),
            "reasoning_effort": "high",
        }
        data = await self._post_json(
            "/v2/chat/completions",
            payload,
            timeout=timeout,
        )
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SarvamProviderError("Sarvam image model returned no message content") from exc
        if isinstance(content, list):
            content = "".join(
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise SarvamProviderError("Sarvam image model returned an empty response")
        return content.strip()

    async def speech_to_text(
        self,
        filename: str,
        content_type: str,
        audio: bytes,
        language_code: str = "unknown",
        mode: str = "transcribe",
    ) -> dict[str, Any]:
        if not audio:
            raise SarvamProviderError("Audio file is empty")
        if mode not in {"transcribe", "translate"}:
            raise SarvamProviderError("Speech mode must be 'transcribe' or 'translate'")
        # MediaRecorder may report a parameterized MIME value such as
        # "audio/webm;codecs=opus". Saaras accepts the WebM container, but its
        # MIME allowlist expects the base media type (audio/webm).
        normalized_content_type = (
            (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
            or "application/octet-stream"
        )
        requested_language = "unknown"
        if language_code and language_code.strip().lower() != "unknown":
            normalized = self.normalize_language(language_code)
            if normalized not in SPEECH_LANGUAGES:
                raise SarvamProviderError(f"Speech recognition is not configured for '{language_code}'")
            requested_language = LANGUAGE_CODES[normalized]
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(70.0, connect=10.0),
            ) as client:
                response = await client.post(
                    "/speech-to-text",
                    headers=self.headers,
                    data={
                        "model": "saaras:v4",
                        "mode": mode,
                        "language_code": requested_language,
                    },
                    files={"file": (filename, audio, normalized_content_type)},
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            try:
                body = exc.response.json()
                detail = body.get("error") or body.get("message") or body.get("detail") or ""
                if isinstance(detail, dict):
                    detail = detail.get("message") or detail.get("code") or ""
                detail = str(detail)[:240]
            except ValueError:
                detail = ""
            message = (
                "Sarvam rejected the speech request. Check the API key and Saaras access."
                if status_code in {401, 403}
                else "Sarvam speech request exceeded a rate limit or account quota."
                if status_code == 429
                else f"Sarvam speech service returned HTTP {status_code}. Check the audio file and selected language."
            )
            if detail:
                message = f"{message} Provider detail: {detail}"
            raise SarvamProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamProviderError(
                "Could not reach Sarvam speech recognition. Check Render network access and provider status."
            ) from exc
        transcript = data.get("transcript") if isinstance(data, dict) else None
        if not isinstance(transcript, str):
            raise SarvamProviderError("Sarvam speech recognition returned no transcript")
        return {
            "transcript": transcript,
            "language_code": data.get("language_code"),
            "language_probability": data.get("language_probability"),
            "provider": "Sarvam Saaras v4",
            "mode": mode,
        }

    @staticmethod
    def _merge_wav_chunks(chunks: list[bytes]) -> bytes:
        """Join PCM WAV chunks without corrupting their headers or frame boundaries."""
        if not chunks:
            raise SarvamProviderError("Sarvam TTS returned no audio chunks.")
        frames: list[bytes] = []
        expected = None
        for index, chunk in enumerate(chunks):
            try:
                with wave.open(io.BytesIO(chunk), "rb") as audio:
                    params = audio.getparams()
                    signature = (
                        params.nchannels,
                        params.sampwidth,
                        params.framerate,
                        params.comptype,
                        params.compname,
                    )
                    if expected is None:
                        expected = signature
                    elif signature != expected:
                        raise SarvamProviderError(
                            "Sarvam TTS returned incompatible audio formats across text chunks."
                        )
                    frames.append(audio.readframes(audio.getnframes()))
            except (wave.Error, EOFError) as exc:
                raise SarvamProviderError(
                    f"Sarvam TTS returned an invalid WAV audio chunk ({index + 1})."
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
                for frame_data in frames:
                    merged.writeframes(frame_data)
        except (wave.Error, OSError) as exc:
            raise SarvamProviderError("Could not merge the generated speech audio.") from exc
        return output.getvalue()

    async def text_to_speech(self, text: str, language: str) -> bytes:
        normalized = self.normalize_language(language)
        if normalized not in TTS_LANGUAGES:
            raise SarvamUnsupportedLanguage(
                f"Sarvam Bulbul v3 does not list '{normalized}' for text-to-speech. "
                "Use an installed browser voice if one is available."
            )
        if not text.strip():
            raise SarvamProviderError("Text-to-speech input is empty.")

        # The provider has a per-request text limit. Split on paragraph/sentence
        # boundaries and return one playable WAV file to the frontend.
        pieces = self._split_text(text, limit=1800)
        audio_chunks: list[bytes] = []
        for piece in pieces:
            data = await self._post_json(
                "/text-to-speech",
                {
                    "text": piece,
                    "language_code": LANGUAGE_CODES[normalized],
                    "model": "bulbul:v3",
                    "speaker": TTS_SPEAKERS[normalized],
                    "output_audio_codec": "wav",
                },
                timeout=90.0,
            )
            audios = data.get("audios")
            if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
                raise SarvamProviderError("Sarvam TTS did not return audio")
            try:
                audio_chunks.append(base64.b64decode(audios[0], validate=True))
            except (ValueError, base64.binascii.Error) as exc:
                raise SarvamProviderError("Sarvam TTS returned invalid audio data") from exc

        return self._merge_wav_chunks(audio_chunks)
