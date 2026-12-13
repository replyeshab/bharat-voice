"""Single-provider OCR adapter built on Google Cloud Vision.

Dense newspaper/document pages use DOCUMENT_TEXT_DETECTION. Sparse text in
posters, labels and signboards uses TEXT_DETECTION. PDFs are rasterized page
by page and sent through the same Vision API; searchable PDF text layers are
preserved directly because they are already machine-readable.
"""
import base64
import io
import math
import re
import unicodedata
from typing import Any

import fitz
import httpx
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from app.core.config import settings
from app.services.image_documents import (
    SUPPORTED_IMAGE_TYPES,
    image_pages_as_jpegs,
)


GOOGLE_VISION_LANGUAGES = {
    "en", "bn", "gu", "hi", "kn", "ml", "mr", "ne", "pa", "ta", "te",
    "as", "or", "sa", "ur", "kha",
}
GOOGLE_VISION_EXPERIMENTAL_LANGUAGES = {"as", "or", "sa", "ur"}
GOOGLE_VISION_MAPPED_LANGUAGES = {"kha"}
GOOGLE_DOCUMENT_MODES = {"document"}
GOOGLE_SCENE_MODES = {"scene"}
MAX_IMAGE_PIXELS = 40_000_000
MAX_PDF_PAGES = 30
PDF_RENDER_SCALE = 4.0
MAX_VISION_IMAGE_BYTES = 6_000_000


class GoogleVisionNotConfigured(RuntimeError):
    pass


class GoogleVisionProviderError(RuntimeError):
    pass


def _clean_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value or "")
    value = value.replace("\x00", "").replace("\u00ad", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+\n", "\n", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    value = re.sub(r"[ \t]{2,}", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _usable_pdf_text(value: str) -> bool:
    words = re.findall(r"\w+", value, flags=re.UNICODE)
    return sum(ch.isalnum() for ch in value) >= 24 and len(words) >= 4


class GoogleVisionClient:
    endpoint = "https://vision.googleapis.com/v1/images:annotate"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or settings.google_cloud_vision_api_key
        if not self.api_key:
            raise GoogleVisionNotConfigured(
                "Google Cloud Vision OCR requires GOOGLE_CLOUD_VISION_API_KEY on the backend."
            )

    @staticmethod
    def extract_response_text(payload: dict[str, Any]) -> str:
        responses = payload.get("responses")
        if not isinstance(responses, list) or not responses:
            raise GoogleVisionProviderError("Google Vision returned no annotation response.")
        response = responses[0]
        if not isinstance(response, dict):
            raise GoogleVisionProviderError("Google Vision returned an invalid annotation response.")

        error = response.get("error")
        if isinstance(error, dict) and error.get("message"):
            raise GoogleVisionProviderError(str(error["message"])[:400])

        full_text = response.get("fullTextAnnotation")
        if isinstance(full_text, dict):
            text = full_text.get("text")
            if isinstance(text, str) and text.strip():
                return _clean_text(text)

        annotations = response.get("textAnnotations")
        if isinstance(annotations, list) and annotations:
            first = annotations[0]
            if isinstance(first, dict):
                text = first.get("description")
                if isinstance(text, str) and text.strip():
                    return _clean_text(text)

        raise GoogleVisionProviderError(
            "No readable text was detected. Try a sharper image, better lighting or a closer crop."
        )

    @staticmethod
    def _encode_jpeg(image: Image.Image) -> bytes:
        """Keep one base64 image small enough for Vision's 10 MB JSON request cap."""
        working = image.convert("RGB")
        qualities = (96, 94, 92, 90, 88, 86)
        while True:
            for quality in qualities:
                output = io.BytesIO()
                working.save(
                    output,
                    format="JPEG",
                    quality=quality,
                    optimize=True,
                    progressive=True,
                )
                encoded = output.getvalue()
                if len(encoded) <= MAX_VISION_IMAGE_BYTES:
                    return encoded
            width, height = working.size
            if min(width, height) <= 1200:
                raise GoogleVisionProviderError(
                    "This image is too large for a safe Vision request. Crop the text area or upload a smaller image."
                )
            working = working.resize(
                (max(1, round(width * 0.88)), max(1, round(height * 0.88))),
                Image.Resampling.LANCZOS,
            )

    @staticmethod
    def _image_bytes(content: bytes, content_type: str) -> tuple[bytes, str]:
        if not content:
            raise GoogleVisionProviderError("The uploaded image is empty.")
        if content_type not in SUPPORTED_IMAGE_TYPES:
            raise GoogleVisionProviderError(
                "Google Vision OCR accepts PNG, JPEG, WEBP, BMP, GIF or TIFF images."
            )
        try:
            with Image.open(io.BytesIO(content)) as opened:
                image = ImageOps.exif_transpose(opened)
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise GoogleVisionProviderError(
                        "The image is too large to process safely. Resize it or upload a crop."
                    )
                if image.mode in {"RGBA", "LA"}:
                    rgba = image.convert("RGBA")
                    background = Image.new("RGBA", rgba.size, "white")
                    image = Image.alpha_composite(background, rgba).convert("RGB")
                else:
                    image = image.convert("RGB")
                if content_type == "image/png":
                    output = io.BytesIO()
                    image.save(output, format="PNG", optimize=True)
                    lossless = output.getvalue()
                    if len(lossless) <= MAX_VISION_IMAGE_BYTES:
                        return lossless, "image/png"
                # JPEG normalization prevents base64 JSON requests from exceeding 10 MB.
                return GoogleVisionClient._encode_jpeg(image), "image/jpeg"
        except GoogleVisionProviderError:
            raise
        except (OSError, ValueError) as exc:
            raise GoogleVisionProviderError("The uploaded image could not be decoded.") from exc

    @staticmethod
    def _request_for_image(
        image: bytes,
        feature: str,
        language: str | None,
    ) -> dict[str, Any]:
        request: dict[str, Any] = {
            "image": {"content": base64.b64encode(image).decode("ascii")},
            "features": [{"type": feature, "maxResults": 100}],
        }
        hint = (language or "").lower().split("-", 1)[0]
        if hint in GOOGLE_VISION_LANGUAGES:
            request["imageContext"] = {"languageHints": [hint]}
        return request

    @staticmethod
    def _enhance_scan_image(content: bytes) -> bytes:
        """Create one restrained grayscale/contrast/sharpened variant for weak scans."""
        try:
            with Image.open(io.BytesIO(content)) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
                gray = ImageOps.grayscale(image)
                gray = ImageOps.autocontrast(gray, cutoff=1)
                contrast = ImageEnhance.Contrast(gray).enhance(1.25)
                sharpened = contrast.filter(
                    ImageFilter.UnsharpMask(radius=1.1, percent=135, threshold=3)
                )
                return GoogleVisionClient._encode_jpeg(sharpened.convert("RGB"))
        except (OSError, ValueError) as exc:
            raise GoogleVisionProviderError(
                "The scan could not be enhanced for a second OCR attempt."
            ) from exc

    async def _annotate_image_with_retry(
        self,
        image: bytes,
        feature: str,
        language: str | None,
    ) -> str:
        """Retry once on an enhanced scan only when the first result contains no text."""
        first_request = self._request_for_image(image, feature, language)
        try:
            return (await self._annotate([first_request]))[0]
        except GoogleVisionProviderError as exc:
            if "No readable text was detected" not in str(exc):
                raise
        enhanced = self._enhance_scan_image(image)
        retry_request = self._request_for_image(enhanced, feature, language)
        return (await self._annotate([retry_request]))[0]

    async def _annotate(self, requests: list[dict[str, Any]]) -> list[str]:
        if not requests:
            return []
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(90.0, connect=15.0)
            ) as client:
                response = await client.post(
                    self.endpoint,
                    headers={
                        "X-goog-api-key": self.api_key,
                        "Content-Type": "application/json",
                    },
                    json={"requests": requests},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            self._raise_provider_error(exc)
        except (httpx.HTTPError, ValueError) as exc:
            raise GoogleVisionProviderError(
                "Could not reach Google Cloud Vision. Check the backend network and provider status."
            ) from exc

        if not isinstance(payload, dict):
            raise GoogleVisionProviderError("Google Vision returned an invalid response.")
        responses = payload.get("responses")
        if not isinstance(responses, list) or len(responses) != len(requests):
            raise GoogleVisionProviderError("Google Vision returned an incomplete batch response.")
        extracted: list[str] = []
        for response_item in responses:
            extracted.append(self.extract_response_text({"responses": [response_item]}))
        return extracted

    @staticmethod
    def _raise_provider_error(exc: httpx.HTTPStatusError) -> None:
        status_code = exc.response.status_code
        detail = ""
        reason = ""
        service = ""
        try:
            payload = exc.response.json()
            error_payload = payload.get("error", {}) if isinstance(payload, dict) else {}
            if isinstance(error_payload, dict):
                detail = str(error_payload.get("message", ""))[:240]
                error_details = error_payload.get("details", [])
                if isinstance(error_details, list):
                    for item in error_details:
                        if not isinstance(item, dict):
                            continue
                        reason = reason or str(item.get("reason", ""))
                        metadata = item.get("metadata", {})
                        if isinstance(metadata, dict):
                            service = service or str(metadata.get("service", ""))
                        error_info = item.get("errorInfo", {})
                        if isinstance(error_info, dict):
                            reason = reason or str(error_info.get("reason", ""))
                            metadata = error_info.get("metadata", {})
                            if isinstance(metadata, dict):
                                service = service or str(metadata.get("service", ""))
        except (ValueError, AttributeError, TypeError):
            pass

        message = (
            "Google Cloud Vision rejected the key or API permissions."
            if status_code in {401, 403}
            else "Google Cloud Vision quota or billing limit was reached."
            if status_code in {402, 429}
            else f"Google Cloud Vision returned HTTP {status_code}."
        )
        if reason == "SERVICE_DISABLED":
            message += " Enable Cloud Vision API in the same Google Cloud project that owns this API key."
        elif reason in {"API_KEY_SERVICE_BLOCKED", "API_KEY_INVALID"}:
            message += " Check that this API key is valid and restricted to Cloud Vision API."
        elif reason in {"API_KEY_IP_ADDRESS_BLOCKED", "API_KEY_HTTP_REFERRER_BLOCKED"}:
            message += " The key restriction is blocking the Render backend. Remove the application restriction for testing."
        elif reason == "BILLING_DISABLED":
            message += " Attach an active billing account to the Google Cloud project that owns this API key."
        if service:
            message += f" Google service: {service}."
        if reason:
            message += f" Google reason: {reason}."
        if detail:
            message += f" Provider detail: {detail}"
        raise GoogleVisionProviderError(message) from exc

    async def extract_scene_text(
        self,
        content: bytes,
        content_type: str,
        language: str,
    ) -> str:
        """Read sparse text in photos: posters, shop signs, labels and signboards."""
        if language not in GOOGLE_VISION_LANGUAGES:
            raise GoogleVisionProviderError(
                f"Google Cloud Vision does not list '{language}' as a configured OCR language."
            )
        image, _ = self._image_bytes(content, content_type)
        return await self._annotate_image_with_retry(image, "TEXT_DETECTION", language)

    async def extract_document_text(
        self,
        content: bytes,
        content_type: str,
        language: str,
    ) -> str:
        """Read dense document text using DOCUMENT_TEXT_DETECTION only."""
        if language not in GOOGLE_VISION_LANGUAGES:
            raise GoogleVisionProviderError(
                f"Google Cloud Vision does not list '{language}' as a configured OCR language."
            )

        if content_type != "application/pdf":
            try:
                image_pages = image_pages_as_jpegs(content, content_type)
            except ValueError as exc:
                raise GoogleVisionProviderError(str(exc)) from exc
            page_results = []
            for page_index, image in enumerate(image_pages):
                extracted = await self._annotate_image_with_retry(
                    image, "DOCUMENT_TEXT_DETECTION", language
                )
                page_results.append(extracted)
            if len(page_results) == 1:
                return page_results[0]
            return _clean_text("\n\n".join(
                f"--- Page {index + 1} ---\n{value}"
                for index, value in enumerate(page_results)
                if value
            ))[:100000]

        try:
            with fitz.open(stream=content, filetype="pdf") as pdf:
                if pdf.page_count == 0:
                    raise GoogleVisionProviderError("The PDF contains no pages.")
                if pdf.page_count > MAX_PDF_PAGES:
                    raise GoogleVisionProviderError(
                        f"This PDF has {pdf.page_count} pages. Split it into files of {MAX_PDF_PAGES} pages or fewer."
                    )

                page_results: list[str] = []
                for page_index, page in enumerate(pdf):
                    embedded = _clean_text(page.get_text("text", sort=True))
                    if _usable_pdf_text(embedded):
                        # An existing PDF text layer is already machine-readable; do not OCR it again.
                        page_results.append(embedded)
                        continue

                    width = max(1.0, float(page.rect.width))
                    height = max(1.0, float(page.rect.height))
                    scale = min(PDF_RENDER_SCALE, math.sqrt(MAX_IMAGE_PIXELS / (width * height)))
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
                        raise GoogleVisionProviderError(
                            f"PDF page {page_index + 1} is too large to render safely."
                        )
                    with Image.open(io.BytesIO(pixmap.tobytes("png"))) as rendered:
                        image = self._encode_jpeg(rendered.convert("RGB"))

                    # One page per JSON request stays below Google's 10 MB request limit
                    # and avoids keeping all rendered pages in memory at once. If the
                    # first scan has no readable text, retry once with contrast and
                    # sharpening rather than making repeated paid calls.
                    extracted = await self._annotate_image_with_retry(
                        image, "DOCUMENT_TEXT_DETECTION", language
                    )
                    page_results.append(extracted)

        except GoogleVisionProviderError:
            raise
        except (fitz.FileDataError, RuntimeError, ValueError, OSError) as exc:
            raise GoogleVisionProviderError("The uploaded PDF could not be rendered for OCR.") from exc

        pages = [
            f"--- Page {index + 1} ---\n{value}" if len(page_results) > 1 else value
            for index, value in enumerate(page_results)
            if value
        ]
        result = _clean_text("\n\n".join(pages))
        if not result:
            raise GoogleVisionProviderError(
                "No readable text was found in the PDF. Try a sharper scan or upload individual page images."
            )
        return result[:100000]
