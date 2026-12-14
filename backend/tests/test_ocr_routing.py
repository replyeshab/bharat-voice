import pytest

from app.core.config import settings
from app.services.ocr_routing import (
    OCRRoutingError,
    configured_ocr_routes,
    normalize_ocr_language,
    select_ocr_route,
)


def test_language_normalization_handles_locale_and_od_alias():
    assert normalize_ocr_language("bn-IN") == "bn"
    assert normalize_ocr_language("od") == "or"
    assert normalize_ocr_language("EN_us") == "en"


def test_sarvam_is_preferred_for_handwriting_capable_document_ai(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", "configured")
    monkeypatch.setattr(settings, "bodhan_api_key", "configured")
    monkeypatch.setattr(settings, "google_cloud_vision_api_key", "configured")

    routes = configured_ocr_routes("bn")

    assert [route.provider for route in routes] == [
        "sarvam_vision", "bodhan", "google_vision"
    ]
    assert select_ocr_route("bn").provider == "sarvam_vision"
    assert select_ocr_route("bn").mode == "document"


def test_router_uses_next_eligible_configured_provider(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    monkeypatch.setattr(settings, "bodhan_api_key", "configured")
    monkeypatch.setattr(settings, "google_cloud_vision_api_key", "configured")

    assert select_ocr_route("bn").provider == "bodhan"
    assert select_ocr_route("kha").provider == "google_vision"


def test_router_rejects_unsupported_or_unconfigured_language(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    monkeypatch.setattr(settings, "bodhan_api_key", None)
    monkeypatch.setattr(settings, "google_cloud_vision_api_key", None)

    with pytest.raises(OCRRoutingError, match="No OCR provider is configured"):
        select_ocr_route("en")

    with pytest.raises(OCRRoutingError, match="No supported OCR engine"):
        select_ocr_route("xyz")
