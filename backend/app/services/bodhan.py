"""Optional Bodhan AI adapters for Indic OCR and multilingual speech synthesis.

Bodhan is a metered hosted API. These adapters are called only when the
backend has BODHAN_API_KEY configured and the user explicitly selects
Bodhan OCR, or when Sarvam cannot synthesize a language and the optional
Bodhan TTS fallback is enabled by configuration.
"""
import base64
import io
import json
import math
import re
import unicodedata
import wave
from pathlib import Path
from typing import Any

import fitz
import httpx
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from app.core.config import settings
from app.services.image_documents import SUPPORTED_IMAGE_TYPES, image_pages_as_jpegs


BODHAN_OCR_LANGUAGES = {
    "as", "bn", "brx", "doi", "en", "gu", "hi", "kn", "ks", "kok", "mai",
    "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}
BODHAN_TTS_LANGUAGES = set(BODHAN_OCR_LANGUAGES)
BODHAN_TTS_PREVIEW_LANGUAGES = {"brx", "doi", "kok", "ks", "mai", "mni", "ne", "sa", "sat", "sd"}
BODHAN_TTS_PRODUCTION_LANGUAGES = BODHAN_TTS_LANGUAGES - BODHAN_TTS_PREVIEW_LANGUAGES
BODHAN_MAX_PDF_PAGES = 30
BODHAN_MAX_IMAGE_PIXELS = 24_000_000
BODHAN_MAX_IMAGE_BYTES = 4_000_000
BODHAN_DEFAULT_VOICE = "Kavya"
BODHAN_LANGUAGE_VOICES = {
    "as": "Prastuti", "bn": "Ishita", "brx": "Gwrbw", "doi": "Preeti",
    "gu": "Dhara", "hi": "Kavya", "kn": "Deepika", "kok": "Anjali",
    "ks": "Zoon", "mai": "Vaidehi", "ml": "Lakshmi", "mni": "Thoibi",
    "mr": "Anagha", "ne": "Srijana", "or": "Itishree", "pa": "Kaur",
    "sa": "Bharati", "sat": "Phulmani", "sd": "Moomal", "ta": "Anitha",
    "te": "Sravani", "ur": "Saba", "en": "Amit",
}


class BodhanNotConfigured(RuntimeError):
    """Raised when a Bodhan API key is not configured."""


class BodhanProviderError(RuntimeError):
    """Raised when Bodhan rejects or cannot process a request."""


def _short_language(code: str) -> str:
    normalized = (code or "en").strip().lower().replace("_", "-")
    short = normalized.split("-", 1)[0]
    if short == "od":
        return "or"
    return short


def _clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    text = text.replace("\x00", "").replace("\u00ad", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_speech_text(text: str, limit: int = 220) -> list[str]:
    remaining = text.strip()
    chunks: list[str] = []
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        cut = max(
            remaining.rfind("\n", 0, limit),
            remaining.rfind(". ", 0, limit),
            remaining.rfind("।", 0, limit),
            remaining.rfind("? ", 0, limit),
            remaining.rfind("! ", 0, limit),
        )
        if cut < limit // 2:
            cut = remaining.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        end = cut + (1 if remaining[cut:cut + 1] in {".", "।", "?", "!"} else 0)
        piece = remaining[:end].strip()
        if piece:
            chunks.append(piece)
        remaining = remaining[end:].strip()
    return chunks


def _merge_wav_chunks(chunks: list[bytes]) -> bytes:
    frames: list[bytes] = []
    signature: tuple[Any, ...] | None = None
    for index, chunk in enumerate(chunks):
        try:
            with wave.open(io.BytesIO(chunk), "rb") as audio:
                params = audio.getparams()
                current = (
                    params.nchannels, params.sampwidth, params.framerate,
                    params.comptype, params.compname,
                )
                if signature is None:
                    signature = current
                elif current != signature:
                    raise BodhanProviderError(
                        "Bodhan returned incompatible WAV formats for different text chunks."
                    )
                frames.append(audio.readframes(audio.getnframes()))
        except (wave.Error, EOFError) as exc:
            raise BodhanProviderError(
                f"Bodhan returned an invalid WAV audio chunk ({index + 1})."
            ) from exc

    output = io.BytesIO()
    try:
        with wave.open(output, "wb") as merged:
            if signature is None:
                raise BodhanProviderError("Bodhan returned no audio chunks.")
            channels, width, rate, compression, compression_name = signature
            merged.setnchannels(channels)
            merged.setsampwidth(width)
            merged.setframerate(rate)
            merged.setcomptype(compression, compression_name)
            for data in frames:
                merged.writeframes(data)
    except (wave.Error, OSError) as exc:
        raise BodhanProviderError("Could not combine Bodhan speech chunks.") from exc
    return output.getvalue()


class BodhanClient:
    def __init__(self) -> None:
        if not settings.bodhan_api_key:
            raise BodhanNotConfigured(
                "Bodhan is not configured. Add BODHAN_API_KEY to the backend environment."
            )
        self.base_url = settings.bodhan_api_base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {settings.bodhan_api_key}"}

    def _raise_http_error(self, exc: httpx.HTTPStatusError, operation: str) -> None:
        code = exc.response.status_code
        detail = ""
        try:
            payload = exc.response.json()
            if isinstance(payload, dict):
                error = payload.get("error") or payload.get("detail") or payload.get("message")
                detail = str(error)[:240] if error else ""
        except (ValueError, TypeError):
            pass
        message = (
            "Bodhan rejected the API key."
            if code in {401, 403}
            else "Bodhan credit, quota or request-rate limit was reached."
            if code == 429
            else f"Bodhan returned HTTP {code} during {operation}."
        )
        if detail:
            message = f"{message} Provider detail: {detail}"
        raise BodhanProviderError(message) from exc

    @staticmethod
    def _encode_image(image: Image.Image) -> bytes:
        working = image.convert("RGB")
        if working.width * working.height > BODHAN_MAX_IMAGE_PIXELS:
            scale = math.sqrt(BODHAN_MAX_IMAGE_PIXELS / (working.width * working.height))
            working = working.resize(
                (max(1, int(working.width * scale)), max(1, int(working.height * scale))),
                Image.Resampling.LANCZOS,
            )
        while True:
            output = io.BytesIO()
            working.save(output, format="JPEG", quality=92, optimize=True)
            encoded = output.getvalue()
            if len(encoded) <= BODHAN_MAX_IMAGE_BYTES:
                return encoded
            width, height = working.size
            if min(width, height) <= 900:
                raise BodhanProviderError(
                    "This page image is too large for Bodhan OCR. Crop it or upload a smaller scan."
                )
            working = working.resize(
                (max(1, round(width * 0.85)), max(1, round(height * 0.85))),
                Image.Resampling.LANCZOS,
            )

    @staticmethod
    def _enhance_scan_image(content: bytes) -> bytes:
        """Create one grayscale, autocontrast and sharpened OCR retry variant."""
        try:
            with Image.open(io.BytesIO(content)) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
                gray = ImageOps.grayscale(image)
                gray = ImageOps.autocontrast(gray, cutoff=1)
                contrast = ImageEnhance.Contrast(gray).enhance(1.3)
                sharpened = contrast.filter(
                    ImageFilter.UnsharpMask(radius=1.0, percent=125, threshold=3)
                )
                return BodhanClient._encode_image(sharpened.convert("RGB"))
        except (OSError, ValueError) as exc:
            raise BodhanProviderError(
                "The scan could not be enhanced for a second IndicOCR attempt."
            ) from exc

    @staticmethod
    def _extract_message_text(payload: dict[str, Any]) -> str:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise BodhanProviderError("Bodhan OCR returned no choices.")
        message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            text = _clean_text(content)
        elif isinstance(content, list):
            parts = [
                str(item.get("text", ""))
                for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ]
            text = _clean_text("\n".join(parts))
        else:
            text = ""
        if not text:
            raise BodhanProviderError("Bodhan OCR returned an empty page.")
        return text

    async def _post_ocr_page(self, image_bytes: bytes) -> str:
        data_uri = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "model": "indic-ocr",
            "messages": [{
                "role": "user",
                "content": [{
                    "type": "image_url",
                    "image_url": {"url": data_uri},
                }],
            }],
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(150.0, connect=20.0)
            ) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={**self.headers, "Content-Type": "application/json"},
                    json=payload,
                )
                response.raise_for_status()
                result = response.json()
        except httpx.HTTPStatusError as exc:
            self._raise_http_error(exc, "document OCR")
        except (httpx.HTTPError, ValueError) as exc:
            raise BodhanProviderError(
                "Could not reach Bodhan IndicOCR. Check the backend network and provider status."
            ) from exc
        if not isinstance(result, dict):
            raise BodhanProviderError("Bodhan OCR returned an invalid response.")
        return self._extract_message_text(result)

    async def extract_document_text(self, content: bytes, content_type: str) -> str:
        """OCR a PNG/JPEG image or a PDF by sending one rendered page per API call."""
        if content_type != "application/pdf" and content_type not in SUPPORTED_IMAGE_TYPES:
            raise BodhanProviderError(
                "Bodhan IndicOCR accepts PDF, PNG, JPEG, WEBP, BMP, GIF or TIFF documents."
            )
        pages: list[tuple[int, bytes | None, str | None]] = []
        if content_type == "application/pdf":
            try:
                with fitz.open(stream=content, filetype="pdf") as pdf:
                    if pdf.page_count == 0:
                        raise BodhanProviderError("The PDF contains no pages.")
                    if pdf.page_count > BODHAN_MAX_PDF_PAGES:
                        raise BodhanProviderError(
                            f"Bodhan OCR is limited to {BODHAN_MAX_PDF_PAGES} pages per upload. Split the PDF into smaller files."
                        )
                    for index, page in enumerate(pdf):
                        embedded = _clean_text(page.get_text("text", sort=True))
                        embedded_words = re.findall(r"\w+", embedded, flags=re.UNICODE)
                        embedded_characters = sum(character.isalnum() for character in embedded)
                        if embedded_characters >= 24 and len(embedded_words) >= 4:
                            # Searchable PDF pages should not consume a paid OCR call.
                            pages.append((index + 1, None, embedded))
                            continue
                        width = max(1.0, float(page.rect.width))
                        height = max(1.0, float(page.rect.height))
                        scale = min(4.0, math.sqrt(BODHAN_MAX_IMAGE_PIXELS / (width * height)))
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                        with Image.open(io.BytesIO(pixmap.tobytes("png"))) as rendered:
                            pages.append((index + 1, self._encode_image(rendered), None))
            except BodhanProviderError:
                raise
            except (fitz.FileDataError, RuntimeError, ValueError, OSError) as exc:
                raise BodhanProviderError("The uploaded PDF could not be rendered for Bodhan OCR.") from exc
        else:
            try:
                image_pages = image_pages_as_jpegs(content, content_type)
                pages.extend(
                    (page_number, image_bytes, None)
                    for page_number, image_bytes in enumerate(image_pages, start=1)
                )
            except ValueError as exc:
                raise BodhanProviderError(str(exc)) from exc

        extracted: list[str] = []
        for page_number, image_bytes, embedded_text in pages:
            if embedded_text is not None:
                page_text = embedded_text
            else:
                page_image = image_bytes or b""
                try:
                    page_text = await self._post_ocr_page(page_image)
                except BodhanProviderError as exc:
                    # Retry only when the provider returned an empty page. Do not
                    # repeat paid requests for auth, billing, quota or network errors.
                    if "empty page" not in str(exc).lower():
                        raise
                    enhanced_image = self._enhance_scan_image(page_image)
                    page_text = await self._post_ocr_page(enhanced_image)
            if page_text:
                extracted.append(
                    f"--- Page {page_number} ---\n{page_text}" if len(pages) > 1 else page_text
                )
        result = _clean_text("\n\n".join(extracted))
        if not result:
            raise BodhanProviderError("Bodhan OCR did not find readable text in this document.")
        return result[:100000]

    async def _post_speech_chunk(self, text: str, language: str) -> bytes:
        payload = {
            "model": "indic-speak",
            "input": text,
            "voice": (
                settings.bodhan_tts_voice
                if settings.bodhan_tts_voice and settings.bodhan_tts_voice.strip().lower() != "auto"
                else BODHAN_LANGUAGE_VOICES.get(language, BODHAN_DEFAULT_VOICE)
            ),
            "instructions": json.dumps({"lang": language}),
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=15.0)
            ) as client:
                response = await client.post(
                    f"{self.base_url}/audio/speech",
                    headers={**self.headers, "Content-Type": "application/json"},
                    json=payload,
                )
                response.raise_for_status()
                audio = response.content
        except httpx.HTTPStatusError as exc:
            self._raise_http_error(exc, "text-to-speech")
        except httpx.HTTPError as exc:
            raise BodhanProviderError(
                "Could not reach Bodhan Indic-Speak. Check the backend network and provider status."
            ) from exc
        if not audio.startswith(b"RIFF") or b"WAVE" not in audio[:16]:
            raise BodhanProviderError("Bodhan returned an invalid WAV audio response.")
        return audio

    async def text_to_speech(self, text: str, language: str) -> bytes:
        code = _short_language(language)
        if code not in BODHAN_TTS_LANGUAGES:
            raise BodhanProviderError(
                f"Bodhan Indic-Speak does not list '{language}' as a supported TTS language."
            )
        chunks = _split_speech_text(text)
        if not chunks:
            raise BodhanProviderError("There is no text to read aloud.")
        audio_chunks: list[bytes] = []
        for chunk in chunks:
            audio_chunks.append(await self._post_speech_chunk(chunk, code))
        return _merge_wav_chunks(audio_chunks)
