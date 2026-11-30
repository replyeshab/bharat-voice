import asyncio
import base64
import io
import re
import zipfile
import wave
from html import unescape
from html.parser import HTMLParser
from typing import Any

import httpx
from PIL import Image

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
        mode: str = "transcribe",
    ) -> dict[str, Any]:
        if not audio:
            raise SarvamProviderError("Audio file is empty")
        if mode not in {"transcribe", "translate"}:
            raise SarvamProviderError("Speech mode must be 'transcribe' or 'translate'")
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
                    files={"file": (filename, audio, content_type or "application/octet-stream")},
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
    def _extract_digitised_text(payload: bytes) -> str:
        def clean_html(value: str) -> str:
            class TextExtractor(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.parts: list[str] = []

                def handle_data(self, data: str):
                    cleaned = data.strip()
                    if cleaned:
                        self.parts.append(cleaned)

            parser = TextExtractor()
            parser.feed(value)
            return "\n".join(parser.parts)

        text_parts: list[str] = []
        if zipfile.is_zipfile(io.BytesIO(payload)):
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                entries = sorted(
                    (item for item in archive.infolist() if not item.is_dir()),
                    key=lambda item: (0 if item.filename.lower().endswith(".md") else 1, item.filename),
                )
                for item in entries:
                    suffix = item.filename.lower().rsplit(".", 1)[-1] if "." in item.filename else ""
                    if suffix not in {"md", "txt", "html", "htm", "json"}:
                        continue
                    raw = archive.read(item)
                    decoded = raw.decode("utf-8-sig", errors="replace").strip()
                    if suffix in {"html", "htm"}:
                        decoded = clean_html(decoded)
                    elif suffix == "json":
                        try:
                            import json
                            parsed = json.loads(decoded)
                            found: list[str] = []
                            def collect(value: Any):
                                if isinstance(value, dict):
                                    for key, child in value.items():
                                        if key.lower() in {"text", "markdown", "content", "value"} and isinstance(child, str):
                                            found.append(child)
                                        else:
                                            collect(child)
                                elif isinstance(value, list):
                                    for child in value:
                                        collect(child)
                            collect(parsed)
                            decoded = "\n".join(found) if found else ""
                        except ValueError:
                            decoded = ""
                    if decoded:
                        text_parts.append(decoded)
        else:
            decoded = payload.decode("utf-8-sig", errors="replace").strip()
            if decoded.startswith("{") or decoded.startswith("["):
                try:
                    import json
                    parsed = json.loads(decoded)
                    found: list[str] = []
                    def collect_plain(value: Any):
                        if isinstance(value, dict):
                            for key, child in value.items():
                                if key.lower() in {"text", "markdown", "content", "value"} and isinstance(child, str):
                                    found.append(child)
                                else:
                                    collect_plain(child)
                        elif isinstance(value, list):
                            for child in value:
                                collect_plain(child)
                    collect_plain(parsed)
                    decoded = "\n".join(found) if found else decoded
                except ValueError:
                    pass
            if "<html" in decoded.lower() or "<body" in decoded.lower():
                decoded = clean_html(decoded)
            if decoded:
                text_parts.append(decoded)
        result = "\n\n".join(part for part in text_parts if part).strip()
        result = unescape(re.sub(r"\n{3,}", "\n\n", result))
        if not result:
            raise SarvamProviderError("Sarvam Vision completed but returned no readable document text.")
        return result[:100000]

    @staticmethod
    def _extract_parse_result_text(payload: dict[str, Any]) -> str:
        """Flatten Sarvam Document AI blocks in their declared page/reading order."""
        documents = payload.get("documents")
        if not isinstance(documents, list):
            result = payload.get("result")
            documents = result.get("documents") if isinstance(result, dict) else None
        if not isinstance(documents, list):
            documents = [payload.get("result", payload)]


        page_parts: list[str] = []
        for document in documents:
            if not isinstance(document, dict):
                continue
            pages = document.get("pages")
            if not isinstance(pages, list):
                continue

            ordered_pages = sorted(
                enumerate(pages),
                key=lambda item: (
                    int(item[1].get("page_num", item[0] + 1))
                    if isinstance(item[1], dict) else item[0] + 1
                ),
            )
            for page_index, page in ordered_pages:
                if not isinstance(page, dict):
                    continue
                blocks = page.get("blocks")
                if not isinstance(blocks, list):
                    continue
                ordered_blocks = sorted(
                    enumerate(blocks),
                    key=lambda item: (
                        int(item[1].get("reading_order", item[0] + 1))
                        if isinstance(item[1], dict) else item[0] + 1
                    ),
                )
                lines = [
                    str(block.get("text", "")).strip()
                    for _, block in ordered_blocks
                    if isinstance(block, dict) and str(block.get("text", "")).strip()
                ]
                if lines:
                    page_num = page.get("page_num", page_index + 1)
                    page_parts.append(
                        "\n\n".join(lines) if len(pages) == 1
                        else f"--- Page {page_num} ---\n" + "\n\n".join(lines)
                    )

        result = "\n\n".join(page_parts).strip()
        if not result:
            raise SarvamProviderError(
                "Sarvam Document AI completed but returned no readable text blocks."
            )
        return result[:100000]

    async def parse_document(
        self,
        filename: str,
        content_type: str,
        document: bytes,
        language: str,
    ) -> str:
        """Run Sarvam Vision's current Document AI Parse workflow."""
        if not document:
            raise SarvamProviderError("The newspaper file is empty.")
        normalized = self.normalize_language(language)
        provider_language = LANGUAGE_CODES[normalized]
        # Parse accepts PDF, JPEG and PNG. Convert the app's accepted WEBP uploads.
        if content_type == "image/webp":
            try:
                with Image.open(io.BytesIO(document)) as image:
                    converted = io.BytesIO()
                    image.convert("RGB").save(converted, format="PNG")
                    document = converted.getvalue()
                content_type = "image/png"
                filename = filename.rsplit(".", 1)[0] + ".png"
            except (OSError, ValueError) as exc:
                raise SarvamProviderError("Could not convert this WEBP image for enhanced OCR.") from exc
        timeout = httpx.Timeout(150.0, connect=15.0)
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=timeout) as client:
                created = await client.post(
                    "/doc-ai/v1/job/parse",
                    headers=self.headers,
                    data={
                        "language": provider_language,
                        "output_format": "json",
                        "content_type": "printed",
                        "model": "sarvam-vision-v1",
                    },
                    files={
                        "file": (
                            filename,
                            document,
                            content_type or "application/octet-stream",
                        )
                    },
                )
                created.raise_for_status()
                job = created.json()
                job_id = job.get("job_id") if isinstance(job, dict) else None
                if not isinstance(job_id, str) or not job_id:
                    raise SarvamProviderError(
                        "Sarvam Document AI did not return a parse job ID."
                    )

                state = ""
                loop = asyncio.get_running_loop()
                deadline = loop.time() + 145
                while loop.time() < deadline:
                    status_response = await client.get(
                        f"/doc-ai/v1/job/{job_id}/status",
                        headers=self.headers,
                    )
                    status_response.raise_for_status()
                    status_payload = status_response.json()
                    state = (
                        str(status_payload.get("status", "")).lower()
                        if isinstance(status_payload, dict) else ""
                    )
                    if state in {"completed", "partially_completed", "failed", "rejected"}:
                        break
                    await asyncio.sleep(2)

                if state not in {"completed", "partially_completed"}:
                    raise SarvamProviderError(
                        "Sarvam Document AI did not finish successfully "
                        f"(status: {state or 'timeout'})."
                    )

                results_response = await client.get(
                    f"/doc-ai/v1/job/{job_id}/results",
                    headers=self.headers,
                )
                results_response.raise_for_status()
                results = results_response.json()
                if not isinstance(results, dict):
                    raise SarvamProviderError(
                        "Sarvam Document AI returned an unexpected results payload."
                    )
                return self._extract_parse_result_text(results)

        except SarvamProviderError:
            raise
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            detail = ""
            try:
                data = exc.response.json()
                detail = str(
                    data.get("message") or data.get("detail") or data.get("error") or ""
                )[:220]
            except ValueError:
                pass
            message = (
                "Sarvam Vision rejected the request. Check your API key and Document AI access."
                if code in {401, 403}
                else "Sarvam Vision requires account credits or billing; check your Sarvam dashboard."
                if code in {402, 429}
                else f"Sarvam Vision returned HTTP {code} while parsing the newspaper."
            )
            if detail:
                message = f"{message} Provider detail: {detail}"
            raise SarvamProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamProviderError(
                "Could not complete Sarvam Vision OCR. Check the provider status and try again."
            ) from exc

    async def digitise_santali_document(
        self,
        filename: str,
        content_type: str,
        document: bytes,
    ) -> str:
        """Backward-compatible alias for the original Santali upload path."""
        return await self.parse_document(filename, content_type, document, "sat")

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
            raise SarvamProviderError(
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
                    "speaker": "shubh",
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
