"""Server-side OCR routing for educational documents.

The browser supplies document language and consent, never a provider/model choice.
Handwritten and mixed-layout study material prefers Sarvam Document AI; supported
fallback providers are selected only when the preferred service is unavailable
at deployment configuration time.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import settings
from app.services.bodhan import BODHAN_OCR_LANGUAGES
from app.services.google_vision import GOOGLE_VISION_LANGUAGES
from app.services.sarvam import LANGUAGE_CODES


@dataclass(frozen=True)
class OCRRoute:
    provider: str
    mode: str = "document"
    reason: str = "Automatically selected for the source language and document format."


class OCRRoutingError(ValueError):
    """No configured OCR provider can process the requested source language."""


def normalize_ocr_language(language: str) -> str:
    value = (language or "en").strip().lower().replace("_", "-").split("-", 1)[0]
    return "or" if value == "od" else value


def configured_ocr_routes(language: str) -> list[OCRRoute]:
    """Return eligible providers in policy order, without making a billable call."""
    code = normalize_ocr_language(language)
    routes: list[OCRRoute] = []

    # Sarvam Parse is the preferred path for scanned, handwritten and mixed-layout
    # learning documents because it returns page structure and reading-order metadata.
    if settings.sarvam_ready and code in LANGUAGE_CODES:
        routes.append(OCRRoute("sarvam_vision"))

    # Provider fallbacks are selected only if configured and language-compatible.
    if settings.bodhan_api_key and code in BODHAN_OCR_LANGUAGES:
        routes.append(OCRRoute("bodhan"))

    if settings.google_vision_ready and code in GOOGLE_VISION_LANGUAGES:
        routes.append(OCRRoute("google_vision"))

    return routes


def select_ocr_route(language: str) -> OCRRoute:
    """Select one configured provider; callers must not accept a client override."""
    routes = configured_ocr_routes(language)
    if routes:
        return routes[0]

    code = normalize_ocr_language(language)
    if not any((
        code in LANGUAGE_CODES,
        code in BODHAN_OCR_LANGUAGES,
        code in GOOGLE_VISION_LANGUAGES,
    )):
        raise OCRRoutingError(
            f"No supported OCR engine currently covers the source language '{code}'."
        )
    raise OCRRoutingError(
        "No OCR provider is configured for this language. Configure Sarvam Vision, "
        "Bodhan IndicOCR or Google Cloud Vision on the backend."
    )
