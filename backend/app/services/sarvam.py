import base64
from typing import Any

import httpx

from app.core.config import settings


class SarvamNotConfigured(RuntimeError):
    pass


class SarvamProviderError(RuntimeError):
    pass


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
# Saaras v4 currently documents these 22 Indian languages plus English.
SPEECH_LANGUAGES = set(LANGUAGE_CODES)
# Bulbul v3 documents 11 language codes; `or` is retained as an app alias for `od`.
TTS_LANGUAGES = {"en", "bn", "hi", "gu", "kn", "ml", "mr", "or", "od", "pa", "ta", "te"}
DETECTION_LANGUAGES = {"en", "hi", "bn", "gu", "kn", "ml", "mr", "or", "od", "pa", "ta", "te"}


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
        pieces = self._split_text(text)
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
        return "\n".join(translated)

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

    async def summarize(self, text: str, max_sentences: int = 3, output_language: str | None = None) -> str:
        language_instruction = (
            f"Write the summary in {output_language}." if output_language
            else "Write the summary in the same language as the source text."
        )
        prompt = (
            "Summarize this news article for a general reader. "
            f"Use at most {max(1, min(max_sentences, 5))} concise sentences. "
            "Preserve names, locations, dates, numbers and uncertainty. "
            "Do not add facts that are not present in the source. "
            f"{language_instruction}\n\nARTICLE:\n{text}"
        )
        data = await self._post_json(
            "/v1/chat/completions",
            {
                "model": settings.sarvam_chat_model,
                "messages": [
                    {"role": "system", "content": "You are a careful multilingual news editor. Never invent facts."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 450,
                "reasoning_effort": None,
            },
            timeout=90.0,
        )
        try:
            summary = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SarvamProviderError("Sarvam Chat Completion did not return summary text") from exc
        if not isinstance(summary, str) or not summary.strip():
            raise SarvamProviderError("Sarvam Chat Completion returned an empty summary")
        return summary.strip()

    async def speech_to_text(
        self,
        filename: str,
        content_type: str,
        audio: bytes,
        language_code: str = "unknown",
    ) -> dict[str, Any]:
        if not audio:
            raise SarvamProviderError("Audio file is empty")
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
                        "mode": "transcribe",
                        "language_code": requested_language,
                    },
                    files={"file": (filename, audio, content_type or "application/octet-stream")},
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamProviderError(
                "Sarvam speech recognition failed. Check the audio format, 30-second limit, API key and credits."
            ) from exc
        transcript = data.get("transcript") if isinstance(data, dict) else None
        if not isinstance(transcript, str):
            raise SarvamProviderError("Sarvam speech recognition returned no transcript")
        return {
            "transcript": transcript,
            "language_code": data.get("language_code"),
            "language_probability": data.get("language_probability"),
            "provider": "Sarvam Saaras v4",
        }

    async def text_to_speech(self, text: str, language: str) -> bytes:
        normalized = self.normalize_language(language)
        if normalized not in TTS_LANGUAGES:
            raise SarvamProviderError(
                f"Sarvam Bulbul TTS does not document support for '{normalized}'. "
                "Use a device voice where available."
            )
        data = await self._post_json(
            "/text-to-speech",
            {
                "text": text[:2500],
                "language_code": LANGUAGE_CODES[normalized],
                "model": "bulbul:v3",
                "speaker": "shubh",
                "output_audio_codec": "wav",
            },
            timeout=90.0,
        )
        audios = data.get("audios")
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise SarvamProviderError("Sarvam TTS did not return audio")
        try:
            return base64.b64decode(audios[0], validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise SarvamProviderError("Sarvam TTS returned invalid audio data") from exc
