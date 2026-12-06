from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers

from app.api import ai


@pytest.mark.asyncio
async def test_speech_translate_normalizes_media_recorder_content_type(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_transcribe(filename, content_type, audio, language_code, provider, mode="transcribe"):
        captured["content_type"] = content_type
        return {
            "transcript": "Hello there.",
            "language_code": "en-IN",
            "language_probability": 0.99,
            "provider": "Sarvam Saaras v4",
        }

    async def fake_translate(self, text, source_language, target_language):
        return "नमस्ते।"

    monkeypatch.setattr(ai, "_transcribe_audio", fake_transcribe)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)

    upload = UploadFile(
        filename="question.webm",
        file=BytesIO(b"fake-audio"),
        headers=Headers({"content-type": "audio/webm;codecs=opus"}),
    )
    result = await ai.speech_translate(
        upload,
        source_language="en-IN",
        target_language="hi-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["content_type"] == "audio/webm"
    assert result["translated_text"] == "नमस्ते।"


@pytest.mark.asyncio
async def test_speech_translate_auto_detects_bengali_and_translates_to_hindi(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        captured["speech_language"] = language_code
        captured["speech_mode"] = mode
        return {
            "transcript": "কলকাতায় বৃষ্টি হয়েছে।",
            "language_code": "bn-IN",
            "language_probability": 0.97,
        }

    async def fake_translate(self, text, source_language, target_language):
        captured["translate"] = (text, source_language, target_language)
        return "कोलकाता में बारिश हुई है।"

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)

    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))
    result = await ai.speech_translate(
        upload,
        source_language="auto",
        target_language="hi-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["speech_language"] == "unknown"
    assert captured["speech_mode"] == "transcribe"
    assert captured["translate"] == ("কলকাতায় বৃষ্টি হয়েছে।", "bn", "hi")
    assert result["source_language"] == "bn"
    assert result["target_language"] == "hi"
    assert result["translated_text"] == "कोलकाता में बारिश हुई है।"
    assert result["auto_detected"] is True


@pytest.mark.asyncio
async def test_speech_translate_supports_english_to_bengali_with_manual_source(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        captured["speech_language"] = language_code
        return {
            "transcript": "The city council approved a new water project.",
            "language_code": "en-IN",
            "language_probability": 0.99,
        }

    async def fake_translate(self, text, source_language, target_language):
        captured["translate"] = (source_language, target_language)
        return "নগর পরিষদ একটি নতুন জল প্রকল্প অনুমোদন করেছে।"

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)

    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))
    result = await ai.speech_translate(
        upload,
        source_language="en-IN",
        target_language="bn-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["speech_language"] == "en-IN"
    assert captured["translate"] == ("en", "bn")
    assert result["source_language"] == "en"
    assert result["target_language"] == "bn"
    assert result["auto_detected"] is False


@pytest.mark.asyncio
async def test_speech_translate_rejects_unrecognised_auto_detect_language(monkeypatch):
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        return {"transcript": "unclear speech", "language_code": "unknown"}

    async def fake_detect_language(self, text):
        return None

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "detect_language", fake_detect_language)

    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))
    with pytest.raises(ai.HTTPException) as error:
        await ai.speech_translate(
            upload,
            source_language="auto",
            target_language="bn",
            user=SimpleNamespace(id="user-1"),
        )
    assert error.value.status_code == 422
    assert "could not be identified reliably" in error.value.detail


@pytest.mark.asyncio
async def test_speech_translate_rejects_same_source_and_target_language(monkeypatch):
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        return {
            "transcript": "नमस्ते।",
            "language_code": "hi-IN",
            "language_probability": 0.99,
        }

    async def unexpected_translate(self, text, source_language, target_language):
        raise AssertionError("An identity translation must be rejected before translation.")

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", unexpected_translate)

    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))
    with pytest.raises(ai.HTTPException) as error:
        await ai.speech_translate(
            upload,
            source_language="auto",
            target_language="hi-IN",
            user=SimpleNamespace(id="user-1"),
        )

    assert error.value.status_code == 422
    assert "same" in error.value.detail


@pytest.mark.asyncio
async def test_speech_translate_supports_manipuri_to_english(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        captured["speech_language"] = language_code
        return {"transcript": "ꯃꯤꯇꯩꯂꯣꯟ", "language_code": "mni-IN", "language_probability": 0.98}

    async def fake_translate(self, text, source_language, target_language):
        captured["pair"] = (source_language, target_language)
        return "Manipuri text translated to English."

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)
    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))

    result = await ai.speech_translate(
        upload,
        source_language="mni-IN",
        target_language="en-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["speech_language"] == "mni-IN"
    assert captured["pair"] == ("mni", "en")
    assert result["source_language"] == "mni"
    assert result["target_language"] == "en"


@pytest.mark.asyncio
async def test_speech_translate_supports_english_to_assamese(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        captured["speech_language"] = language_code
        return {"transcript": "The community meeting starts tomorrow.", "language_code": "en-IN"}

    async def fake_translate(self, text, source_language, target_language):
        captured["pair"] = (source_language, target_language)
        return "সম্প্ৰদায়ৰ সভাখন কাইলৈ আৰম্ভ হ'ব।"

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)
    upload = UploadFile(filename="question.webm", file=BytesIO(b"fake-audio"))

    result = await ai.speech_translate(
        upload,
        source_language="en-IN",
        target_language="as-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["speech_language"] == "en-IN"
    assert captured["pair"] == ("en", "as")
    assert result["source_language"] == "en"
    assert result["target_language"] == "as"


@pytest.mark.parametrize(
    ("detected_code", "expected_source"),
    [("brx-IN", "brx"), ("sat-IN", "sat")],
)
@pytest.mark.asyncio
async def test_speech_translate_auto_detects_supported_tribal_languages(
    monkeypatch, detected_code, expected_source
):
    captured = {}
    monkeypatch.setattr(ai.settings, "sarvam_api_key", "test-key")

    async def fake_speech_to_text(self, filename, content_type, audio, language_code, mode):
        captured["speech_language"] = language_code
        return {
            "transcript": "A community announcement in the detected language.",
            "language_code": detected_code,
            "language_probability": 0.96,
        }

    async def fake_translate(self, text, source_language, target_language):
        captured["pair"] = (source_language, target_language)
        return "Community announcement."

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fake_speech_to_text)
    monkeypatch.setattr(ai.SarvamClient, "translate", fake_translate)
    upload = UploadFile(filename="tribal-language.webm", file=BytesIO(b"fake-audio"))

    result = await ai.speech_translate(
        upload,
        source_language="auto",
        target_language="en-IN",
        user=SimpleNamespace(id="user-1"),
    )

    assert captured["speech_language"] == "unknown"
    assert captured["pair"] == (expected_source, "en")
    assert result["source_language"] == expected_source
    assert result["language_probability"] == 0.96
    assert result["auto_detected"] is True


def test_speech_content_type_strips_media_recorder_codec_parameters(monkeypatch):
    """Chromium's WebM codec parameter must not be sent as part of the MIME type."""
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"transcript": "hello", "language_code": "en-IN"}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, path, headers, data, files):
            captured["mime_type"] = files["file"][2]
            captured["filename"] = files["file"][0]
            return FakeResponse()

    monkeypatch.setattr("app.services.sarvam.httpx.AsyncClient", FakeClient)

    async def run():
        from app.services.sarvam import SarvamClient

        # Instantiate without the config-dependent constructor; only the
        # HTTP request plumbing is under test.
        client = object.__new__(SarvamClient)
        client.base_url = "https://api.sarvam.ai"
        client.headers = {"api-subscription-key": "test-key"}
        return await client.speech_to_text(
            "recording.webm",
            "audio/webm;codecs=opus",
            b"fake-webm-audio",
            "unknown",
            "transcribe",
        )

    import asyncio
    result = asyncio.run(run())
    assert captured["mime_type"] == "audio/webm"
    assert captured["filename"] == "recording.webm"
    assert result["transcript"] == "hello"


@pytest.mark.asyncio
async def test_explicit_google_provider_uses_gemini_audio_recognition(monkeypatch):
    captured = {}

    class FakeGoogleClient:
        async def speech_to_text(self, filename, content_type, audio, language_code):
            captured.update({
                "filename": filename,
                "content_type": content_type,
                "audio": audio,
                "language_code": language_code,
            })
            return {
                "transcript": "ꯃꯩꯇꯩꯂꯣꯟ",
                "language_code": "mni",
                "language_probability": None,
                "provider": "Google Gemini test",
                "mode": "transcribe",
            }

    async def should_not_call_sarvam(*args, **kwargs):
        raise AssertionError("Explicit Google selection must not call Sarvam.")

    monkeypatch.setattr(ai, "GoogleGeminiSpeechClient", FakeGoogleClient)
    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", should_not_call_sarvam)
    result = await ai._transcribe_audio(
        "manipuri.webm", "audio/webm;codecs=opus", b"audio", "mni-IN", "google"
    )
    assert captured["language_code"] == "mni-IN"
    assert result["language_code"] == "mni"


@pytest.mark.asyncio
async def test_auto_speech_provider_falls_back_to_gemini_when_saaras_fails(monkeypatch):
    monkeypatch.setattr(ai.settings, "google_cloud_project_id", "demo-project")

    async def fail_saaras(self, *args, **kwargs):
        raise ai.SarvamProviderError("Saaras unavailable")

    class FakeGoogleClient:
        async def speech_to_text(self, filename, content_type, audio, language_code):
            return {
                "transcript": "Meiteilon audio transcript",
                "language_code": "mni",
                "language_probability": None,
                "provider": "Google Gemini test",
                "mode": "transcribe",
            }

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fail_saaras)
    monkeypatch.setattr(ai, "GoogleGeminiSpeechClient", FakeGoogleClient)
    result = await ai._transcribe_audio(
        "manipuri.webm", "audio/webm", b"audio", "unknown", "auto"
    )
    assert result["language_code"] == "mni"
    assert result["provider"] == "Google Gemini test"


@pytest.mark.asyncio
async def test_text_to_speech_uses_bodhan_when_bulbul_does_not_support_language(monkeypatch):
    from types import SimpleNamespace

    async def fail_bulbul(self, text, language):
        raise ai.SarvamProviderError("Bulbul does not support Manipuri")

    class FakeBodhanClient:
        async def text_to_speech(self, text, language):
            assert text == "ꯃꯩꯇꯩꯂꯣꯟ"
            assert language == "mni"
            return b"fake-wav"

    monkeypatch.setattr(ai.SarvamClient, "text_to_speech", fail_bulbul)
    monkeypatch.setattr(ai, "BodhanClient", FakeBodhanClient)
    response = await ai.text_to_speech(
        {"text": "ꯃꯩꯇꯩꯂꯣꯟ", "language": "mni"},
        user=SimpleNamespace(id="user-1"),
    )
    assert response.body == b"fake-wav"
    assert response.headers["X-Speech-Provider"] == "Bodhan Indic-Speak"


@pytest.mark.asyncio
async def test_google_detected_language_without_sarvam_translation_is_a_clear_422(monkeypatch):
    class FakeGoogleClient:
        async def speech_to_text(self, filename, content_type, audio, language_code):
            return {
                "transcript": "Bonjour, comment allez-vous?",
                "language_code": "fr",
                "language_probability": None,
                "provider": "Google Gemini test",
                "mode": "transcribe",
            }

    monkeypatch.setattr(ai, "GoogleGeminiSpeechClient", FakeGoogleClient)
    upload = UploadFile(filename="french.webm", file=BytesIO(b"fake-audio"))

    with pytest.raises(ai.HTTPException) as error:
        await ai.speech_translate(
            upload,
            source_language="auto",
            target_language="hi-IN",
            speech_provider="google",
            user=SimpleNamespace(id="user-1"),
        )

    assert error.value.status_code == 422
    assert "Sarvam Translate does not support that language yet" in error.value.detail


@pytest.mark.asyncio
async def test_explicit_sravaani_provider_uses_indian_asr(monkeypatch):
    captured = {}

    class FakeSraVaaniClient:
        async def speech_to_text(self, filename, content_type, audio, language_code):
            captured.update({
                "filename": filename,
                "content_type": content_type,
                "language_code": language_code,
            })
            return {
                "transcript": "Gondi sample transcript",
                "language_code": "gon",
                "language_probability": None,
                "provider": "SraVaani test",
                "mode": "transcribe",
            }

    async def should_not_call_sarvam(self, *args, **kwargs):
        raise AssertionError("Explicit SraVaani selection must not call Sarvam.")

    monkeypatch.setattr(ai, "SraVaaniClient", FakeSraVaaniClient)
    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", should_not_call_sarvam)

    result = await ai._transcribe_audio(
        "gondi.webm", "audio/webm;codecs=opus", b"audio", "gon-IN", "sravaani"
    )
    assert captured["language_code"] == "gon-IN"
    assert result["language_code"] == "gon"
    assert result["provider"] == "SraVaani test"


@pytest.mark.asyncio
async def test_auto_provider_falls_back_to_sravaani_after_saaras_failure(monkeypatch):
    monkeypatch.setattr(ai.settings, "google_cloud_project_id", None)

    async def fail_saaras(self, *args, **kwargs):
        raise ai.SarvamProviderError("Saaras unavailable")

    class FakeSraVaaniClient:
        async def speech_to_text(self, filename, content_type, audio, language_code):
            return {
                "transcript": "Garo sample transcript",
                "language_code": "grt",
                "language_probability": None,
                "provider": "SraVaani test",
                "mode": "transcribe",
            }

    monkeypatch.setattr(ai.SarvamClient, "speech_to_text", fail_saaras)
    monkeypatch.setattr(ai, "SraVaaniClient", FakeSraVaaniClient)

    result = await ai._transcribe_audio(
        "garo.webm", "audio/webm", b"audio", "unknown", "auto"
    )
    assert result["language_code"] == "grt"
    assert result["provider"] == "SraVaani test"


@pytest.mark.asyncio
async def test_auto_provider_routes_manual_gondi_language_to_sravaani(monkeypatch):
    captured = {}

    async def fake_transcribe(filename, content_type, audio, language_code, provider, mode):
        captured.update({
            "language_code": language_code,
            "provider": provider,
            "mode": mode,
        })
        return {"transcript": "Gondi transcript", "language_code": "gon", "provider": "SraVaani"}

    monkeypatch.setattr(ai, "_transcribe_audio", fake_transcribe)
    upload = UploadFile(filename="gondi.webm", file=BytesIO(b"fake-audio"))

    result = await ai.speech_to_text(
        upload,
        language_code="gon-IN",
        mode="transcribe",
        speech_provider="auto",
        user=SimpleNamespace(id="user-1"),
    )
    assert captured["language_code"] == "gon-IN"
    assert captured["provider"] == "sravaani"
    assert result["language_code"] == "gon"
