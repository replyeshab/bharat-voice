import base64
import io
import wave
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import ai
from app.services.bodhan import BodhanNotConfigured
from app.services.sarvam import (
    SarvamClient,
    SarvamNotConfigured,
    SarvamProviderError,
    SarvamUnsupportedLanguage,
)


def _wav(frames: int = 12, sample_rate: int = 16000) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(b"\x00\x00" * frames)
    return output.getvalue()


def test_merge_wav_chunks_produces_one_valid_contiguous_wav():
    merged = SarvamClient._merge_wav_chunks([_wav(20), _wav(30)])

    with wave.open(io.BytesIO(merged), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 16000
        assert audio.getnframes() == 50


def test_merge_wav_chunks_rejects_incompatible_sample_rates():
    with pytest.raises(SarvamProviderError, match="incompatible audio formats"):
        SarvamClient._merge_wav_chunks([_wav(10), _wav(10, sample_rate=22050)])


def test_merge_wav_chunks_rejects_invalid_audio():
    with pytest.raises(SarvamProviderError, match="invalid WAV"):
        SarvamClient._merge_wav_chunks([b"not-a-wave-file"])


@pytest.mark.asyncio
async def test_text_to_speech_chunks_long_text_and_merges_audio(monkeypatch):
    client = object.__new__(SarvamClient)
    calls = []

    async def fake_post_json(self, path, payload, timeout=60.0):
        calls.append((path, payload, timeout))
        return {"audios": [base64.b64encode(_wav(10)).decode("ascii")]}

    monkeypatch.setattr(SarvamClient, "_post_json", fake_post_json)
    text = "Bharat Voice reads multilingual news clearly. " * 70

    result = await client.text_to_speech(text, "hi-IN")

    assert len(calls) > 1
    assert all(path == "/text-to-speech" for path, _, _ in calls)
    assert all(len(payload["text"]) <= 1800 for _, payload, _ in calls)
    assert all(payload["language_code"] == "hi-IN" for _, payload, _ in calls)
    assert all(payload["speaker"] == "priya" for _, payload, _ in calls)
    with wave.open(io.BytesIO(result), "rb") as audio:
        assert audio.getnframes() == len(calls) * 10


@pytest.mark.asyncio
async def test_text_to_speech_rejects_empty_text():
    client = object.__new__(SarvamClient)

    with pytest.raises(SarvamProviderError, match="empty"):
        await client.text_to_speech("   ", "hi")


@pytest.mark.asyncio
async def test_text_to_speech_rejects_unsupported_language():
    client = object.__new__(SarvamClient)

    with pytest.raises(SarvamProviderError, match="does not list"):
        await client.text_to_speech("Hello there", "sat")


@pytest.mark.asyncio
async def test_tts_reports_missing_sarvam_key_as_configuration_error(monkeypatch):
    def missing_sarvam():
        raise SarvamNotConfigured("SARVAM_API_KEY is not configured on the backend")

    class MissingBodhan:
        def __init__(self):
            raise BodhanNotConfigured("BODHAN_API_KEY is not configured")

    monkeypatch.setattr(ai, "SarvamClient", missing_sarvam)
    monkeypatch.setattr(ai, "BodhanClient", MissingBodhan)

    with pytest.raises(HTTPException) as error:
        await ai.text_to_speech({"text": "Hello", "language": "en"}, SimpleNamespace())

    assert error.value.status_code == 503
    assert "not configured" in error.value.detail\n    assert "API_KEY" not in error.value.detail
    assert "does not list this language" not in error.value.detail


@pytest.mark.asyncio
async def test_tts_distinguishes_unsupported_language_from_missing_key(monkeypatch):
    class UnsupportedSarvam:
        async def text_to_speech(self, text, language):
            raise SarvamUnsupportedLanguage("Sarvam Bulbul v3 does not list 'sat'.")

    class MissingBodhan:
        def __init__(self):
            raise BodhanNotConfigured("BODHAN_API_KEY is not configured")

    monkeypatch.setattr(ai, "SarvamClient", UnsupportedSarvam)
    monkeypatch.setattr(ai, "BodhanClient", MissingBodhan)

    with pytest.raises(HTTPException) as error:
        await ai.text_to_speech({"text": "Hello", "language": "sat"}, SimpleNamespace())

    assert error.value.status_code == 503
    assert "not supported" in error.value.detail\n    assert "API_KEY" not in error.value.detail
