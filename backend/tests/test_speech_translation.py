from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import UploadFile

from app.api import ai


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
