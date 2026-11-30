import pytest

from app.services.google_vision import (
    GOOGLE_SCENE_EXPERIMENTAL_LANGUAGES,
    GOOGLE_SCENE_LANGUAGES,
    GoogleVisionClient,
    GoogleVisionProviderError,
)
from app.services.sarvam import LANGUAGE_CODES, TRANSLATION_LANGUAGES
from app.api.languages import LANGUAGES


def test_scene_ocr_prefers_structured_full_text():
    payload = {
        "responses": [
            {
                "fullTextAnnotation": {"text": "WELCOME\\nবাংলা সাইনবোর্ড"},
                "textAnnotations": [{"description": "WELCOME"}],
            }
        ]
    }

    assert GoogleVisionClient.extract_response_text(payload) == "WELCOME\\nবাংলা সাইনবোর্ড"


def test_scene_ocr_falls_back_to_top_level_text_annotation():
    payload = {
        "responses": [
            {
                "textAnnotations": [
                    {"description": "MAIN STREET"},
                    {"description": "MAIN"},
                ]
            }
        ]
    }

    assert GoogleVisionClient.extract_response_text(payload) == "MAIN STREET"


def test_scene_ocr_surfaces_provider_errors():
    with pytest.raises(GoogleVisionProviderError, match="quota"):
        GoogleVisionClient.extract_response_text(
            {"responses": [{"error": {"message": "quota exceeded"}}]}
        )


def test_scene_ocr_rejects_empty_or_missing_text():
    with pytest.raises(GoogleVisionProviderError, match="No text"):
        GoogleVisionClient.extract_response_text({"responses": [{}]})


def test_google_scene_language_list_is_explicit_and_marks_experimental_languages():
    assert {"en", "bn", "gu", "hi", "kn", "ml", "mr", "ne", "pa", "ta", "te"} <= GOOGLE_SCENE_LANGUAGES
    assert GOOGLE_SCENE_EXPERIMENTAL_LANGUAGES == {"as", "or", "sa", "ur"}


def test_translation_map_covers_22_indian_languages_and_english():
    # "od" is retained as an alias of Sarvam's "or" code for Odia.
    assert len(TRANSLATION_LANGUAGES - {"od"}) == 23
    assert {"en", "bn", "hi", "as", "or", "ta", "te", "sat"} <= TRANSLATION_LANGUAGES
    assert {"gon", "unr", "kha", "grt", "trp"}.isdisjoint(TRANSLATION_LANGUAGES)
    assert LANGUAGE_CODES["or"] == LANGUAGE_CODES["od"] == "od-IN"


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

    result = await client.extract_scene_text(b"image-bytes", "image/jpeg", "bn-IN")

    assert result == "BUS STOP"
    assert captured["url"].endswith("/images:annotate")
    assert captured["headers"]["X-goog-api-key"] == "test-key"
    request = captured["body"]["requests"][0]
    assert request["features"][0]["type"] == "TEXT_DETECTION"
    assert request["imageContext"]["languageHints"] == ["bn"]



def test_ocr_language_registry_includes_all_mapped_translation_languages():
    registry_codes = {item["code"] for item in LANGUAGES}
    mapped_codes = TRANSLATION_LANGUAGES - {"od"}  # od is an alias for or.
    assert mapped_codes <= registry_codes
    assert {"gon", "unr", "kha", "grt", "trp"} <= registry_codes
