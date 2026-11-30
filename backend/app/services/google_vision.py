"""Google Cloud Vision adapter for sparse scene text (posters, signs and labels).

Uses TEXT_DETECTION, which Google documents as optimized for sparse text in
photographs, including road signs. Dense documents should use Sarvam Parse or
Tesseract's document path instead.
"""
import base64
from typing import Any

import httpx

from app.core.config import settings


GOOGLE_SCENE_LANGUAGES = {
    "en", "bn", "gu", "hi", "kn", "ml", "mr", "ne", "pa", "ta", "te",
    "as", "or", "sa", "ur",
}
GOOGLE_SCENE_EXPERIMENTAL_LANGUAGES = {"as", "or", "sa", "ur"}


class GoogleVisionNotConfigured(RuntimeError):
    pass


class GoogleVisionProviderError(RuntimeError):
    pass


class GoogleVisionClient:
    endpoint = "https://vision.googleapis.com/v1/images:annotate"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or settings.google_cloud_vision_api_key
        if not self.api_key:
            raise GoogleVisionNotConfigured(
                "Scene-text OCR requires GOOGLE_CLOUD_VISION_API_KEY on the backend."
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
                return text.strip()

        annotations = response.get("textAnnotations")
        if isinstance(annotations, list) and annotations:
            first = annotations[0]
            if isinstance(first, dict):
                text = first.get("description")
                if isinstance(text, str) and text.strip():
                    return text.strip()

        raise GoogleVisionProviderError(
            "No text was detected in this image. Try a closer, sharper, well-lit photo."
        )

    async def extract_scene_text(
        self,
        content: bytes,
        content_type: str,
        language: str,
    ) -> str:
        if not content:
            raise GoogleVisionProviderError("The uploaded image is empty.")
        if content_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise GoogleVisionProviderError(
                "Scene-text OCR accepts PNG, JPEG or WEBP images. For PDFs, use Document OCR."
            )

        lang = (language or "").lower().split("-", 1)[0]
        if lang not in GOOGLE_SCENE_LANGUAGES:
            raise GoogleVisionProviderError(
                f"Google scene-text OCR is not enabled for '{language}'. Choose Document OCR instead."
            )

        request_body: dict[str, Any] = {
            "requests": [
                {
                    "image": {"content": base64.b64encode(content).decode("ascii")},
                    "features": [{"type": "TEXT_DETECTION", "maxResults": 100}],
                    "imageContext": {"languageHints": [lang]},
                }
            ]
        }
        timeout = httpx.Timeout(45.0, connect=10.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    self.endpoint,
                    headers={
                        "X-goog-api-key": self.api_key,
                        "Content-Type": "application/json",
                    },
                    json=request_body,
                )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise GoogleVisionProviderError("Google Vision returned an invalid response.")
                return self.extract_response_text(payload)
        except GoogleVisionProviderError:
            raise
        except httpx.HTTPStatusError as exc:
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
                message += " Check that this is the API key string and that its API restrictions allow Cloud Vision API."
            elif reason in {"API_KEY_IP_ADDRESS_BLOCKED", "API_KEY_HTTP_REFERRER_BLOCKED"}:
                message += " The key's application restriction is blocking the Render backend; remove the restriction for testing or allow the backend's static outbound IP."
            elif reason == "BILLING_DISABLED":
                message += " Attach an active billing account to the Google Cloud project that owns this API key."
            if service:
                message += f" Google service: {service}."
            if reason:
                message += f" Google reason: {reason}."
            if detail:
                message += f" Provider detail: {detail}"
            raise GoogleVisionProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GoogleVisionProviderError(
                "Could not reach Google Cloud Vision. Check the backend network and provider status."
            ) from exc
