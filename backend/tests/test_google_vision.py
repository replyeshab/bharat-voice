from io import BytesIO

import fitz
import pytest
from PIL import Image

from app.api.languages import LANGUAGES
from app.services.google_vision import (
    GOOGLE_VISION_EXPERIMENTAL_LANGUAGES,
    GOOGLE_VISION_LANGUAGES,
    GOOGLE_VISION_MAPPED_LANGUAGES,
    GoogleVisionClient,
    GoogleVisionProviderError,
)
from app.services.sarvam import LANGUAGE_CODES, TRANSLATION_LANGUAGES


def _png_bytes() -> bytes:
    image = Image.new("RGB", (320, 120), "white")
    output = BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


def test_vision_prefers_full_text_annotation():
    payload = {
        "responses": [
            {
                "fullTextAnnotation": {"text": "WELCOME\\nবাংলা সাইনবোর্ড"},
                "textAnnotations": [{"description": "WELCOME"}],
            }
        ]
    }

    assert GoogleVisionClient.extract_response_text(payload) == "WELCOME\\nবাংলা সাইনবোর্ড"


def test_vision_falls_back_to_top_level_text_annotation():
    payload = {
        "responses": [
            {"textAnnotations": [{"description": "MAIN STREET"}, {"description": "MAIN"}]}
        ]
    }

    assert GoogleVisionClient.extract_response_text(payload) == "MAIN STREET"


def test_vision_surfaces_provider_errors():
    with pytest.raises(GoogleVisionProviderError, match="quota"):
        GoogleVisionClient.extract_response_text(
            {"responses": [{"error": {"message": "quota exceeded"}}]}
        )


def test_vision_rejects_missing_text():
    with pytest.raises(GoogleVisionProviderError, match="No readable text"):
        GoogleVisionClient.extract_response_text({"responses": [{}]})


def test_google_vision_language_coverage_is_explicit():
    assert {"en", "bn", "gu", "hi", "kn", "ml", "mr", "ne", "pa", "ta", "te"} <= GOOGLE_VISION_LANGUAGES
    assert GOOGLE_VISION_EXPERIMENTAL_LANGUAGES == {"as", "or", "sa", "ur"}
    assert GOOGLE_VISION_MAPPED_LANGUAGES == {"kha"}
    assert {"gon", "unr", "grt", "trp", "sat"}.isdisjoint(GOOGLE_VISION_LANGUAGES)


def test_translation_map_covers_22_indian_languages_and_english():
    assert len(TRANSLATION_LANGUAGES - {"od"}) == 23
    assert {"en", "bn", "hi", "as", "or", "ta", "te", "sat"} <= TRANSLATION_LANGUAGES
    assert {"gon", "unr", "kha", "grt", "trp"}.isdisjoint(TRANSLATION_LANGUAGES)
    assert LANGUAGE_CODES["or"] == LANGUAGE_CODES["od"] == "od-IN"


def test_ocr_language_registry_includes_all_mapped_translation_languages():
    registry_codes = {item["code"] for item in LANGUAGES}
    mapped_codes = TRANSLATION_LANGUAGES - {"od"}
    assert mapped_codes <= registry_codes
    assert {"gon", "unr", "kha", "grt", "trp"} <= registry_codes


@pytest.mark.asyncio
async def test_scene_ocr_sends_text_detection_and_selected_language_hint(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"responses": [{"textAnnotations": [{"description": "BUS STOP"}]}]}

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json
            return FakeResponse()

    monkeypatch.setattr("app.services.google_vision.httpx.AsyncClient", FakeAsyncClient)
    client = GoogleVisionClient(api_key="test-key")
    result = await client.extract_scene_text(_png_bytes(), "image/png", "bn")

    assert result == "BUS STOP"
    assert captured["url"].endswith("/images:annotate")
    assert captured["headers"]["X-goog-api-key"] == "test-key"
    request = captured["body"]["requests"][0]
    assert request["features"][0]["type"] == "TEXT_DETECTION"
    assert request["imageContext"]["languageHints"] == ["bn"]


@pytest.mark.asyncio
async def test_document_image_uses_document_text_detection(monkeypatch):
    captured = {}

    async def fake_annotate(self, requests):
        captured["requests"] = requests
        return ["Headline\\nFirst paragraph"]

    client = GoogleVisionClient(api_key="test-key")
    monkeypatch.setattr(client, "_annotate", fake_annotate.__get__(client, GoogleVisionClient))

    result = await client.extract_document_text(_png_bytes(), "image/png", "bn")

    assert result == "Headline\\nFirst paragraph"
    assert captured["requests"][0]["features"][0]["type"] == "DOCUMENT_TEXT_DETECTION"
    assert captured["requests"][0]["imageContext"]["languageHints"] == ["bn"]


@pytest.mark.asyncio
async def test_document_pdf_keeps_searchable_text_layer_without_ocr(monkeypatch):
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "A searchable newspaper PDF text layer is available here.")
    content = pdf.tobytes()
    pdf.close()

    client = GoogleVisionClient(api_key="test-key")

    async def unexpected_annotate(*args, **kwargs):
        raise AssertionError("Google OCR should not run when the PDF already has a usable text layer")

    monkeypatch.setattr(client, "_annotate", unexpected_annotate)
    result = await client.extract_document_text(content, "application/pdf", "en")

    assert "searchable newspaper PDF text layer" in result


@pytest.mark.asyncio
async def test_document_pdf_renders_scanned_pages_and_preserves_page_order(monkeypatch):
    image = _png_bytes()
    pdf = fitz.open()
    for _ in range(2):
        page = pdf.new_page()
        page.insert_image(page.rect, stream=image)
    content = pdf.tobytes()
    pdf.close()

    client = GoogleVisionClient(api_key="test-key")
    observed = {"calls": 0}

    async def fake_annotate(self, requests):
        assert len(requests) == 1
        observed["requests"] = requests
        page_label = "first" if observed["calls"] == 0 else "second"
        observed["calls"] += 1
        return [f"Newspaper {page_label} page"]

    monkeypatch.setattr(client, "_annotate", fake_annotate.__get__(client, GoogleVisionClient))
    result = await client.extract_document_text(content, "application/pdf", "bn")

    assert result.index("Page 1") < result.index("Newspaper first page")
    assert result.index("Page 2") < result.index("Newspaper second page")
    assert observed["requests"][0]["features"][0]["type"] == "DOCUMENT_TEXT_DETECTION"
    assert observed["calls"] == 2


@pytest.mark.asyncio
async def test_document_image_retries_once_with_enhanced_scan_when_no_text(monkeypatch):
    client = GoogleVisionClient(api_key="test-key")
    attempts = []

    async def fake_annotate(self, requests):
        attempts.append(requests[0])
        if len(attempts) == 1:
            raise GoogleVisionProviderError("No readable text was detected.")
        return ["Recovered headline and newspaper paragraph."]

    monkeypatch.setattr(client, "_annotate", fake_annotate.__get__(client, GoogleVisionClient))
    result = await client.extract_document_text(_png_bytes(), "image/png", "bn")

    assert result == "Recovered headline and newspaper paragraph."
    assert len(attempts) == 2
    assert attempts[0]["features"][0]["type"] == "DOCUMENT_TEXT_DETECTION"
    assert attempts[1]["features"][0]["type"] == "DOCUMENT_TEXT_DETECTION"
    assert attempts[0]["image"]["content"] != attempts[1]["image"]["content"]


@pytest.mark.asyncio
async def test_document_image_does_not_retry_paid_provider_or_network_errors(monkeypatch):
    client = GoogleVisionClient(api_key="test-key")
    observed = {"calls": 0}

    async def fake_annotate(self, requests):
        observed["calls"] += 1
        raise GoogleVisionProviderError("quota exceeded")

    monkeypatch.setattr(client, "_annotate", fake_annotate.__get__(client, GoogleVisionClient))
    with pytest.raises(GoogleVisionProviderError, match="quota"):
        await client.extract_document_text(_png_bytes(), "image/png", "bn")

    assert observed["calls"] == 1


def test_google_vision_pdf_render_scale_is_high_resolution():
    from app.services.google_vision import PDF_RENDER_SCALE

    assert PDF_RENDER_SCALE >= 4.0


@pytest.mark.asyncio
async def test_document_ocr_preserves_multipage_tiff_boundaries(monkeypatch):
    first = Image.new("RGB", (80, 60), "white")
    second = Image.new("RGB", (80, 60), "black")
    output = BytesIO()
    first.save(output, format="TIFF", save_all=True, append_images=[second])
    first.close()
    second.close()

    client = GoogleVisionClient(api_key="test-key")
    observed = []

    async def fake_annotate(self, image, feature, language):
        observed.append((feature, language, image[:2]))
        return f"Recognized TIFF page {len(observed)}"

    monkeypatch.setattr(
        client,
        "_annotate_image_with_retry",
        fake_annotate.__get__(client, GoogleVisionClient),
    )
    result = await client.extract_document_text(output.getvalue(), "image/tiff", "en")

    assert "--- Page 1 ---" in result
    assert "Recognized TIFF page 1" in result
    assert "--- Page 2 ---" in result
    assert "Recognized TIFF page 2" in result
    assert len(observed) == 2
    assert all(feature == "DOCUMENT_TEXT_DETECTION" for feature, _, _ in observed)
    assert all(language == "en" for _, language, _ in observed)
