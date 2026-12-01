import base64
import io
import json
import wave

import pytest

from app.services.google_gemini_speech import (
    GoogleGeminiSpeechClient,
    GoogleGeminiProviderError,
    MODEL_AUDIO_UNDERSTANDING,
    MODEL_TEXT_TO_SPEECH,
)


def _wav_sample() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(b"\x00\x00" * 240)
    return output.getvalue()


def test_normalise_language_recognizes_meiteilon_and_manipuri():
    assert GoogleGeminiSpeechClient._normalise_language("mni-Mtei", None) == "mni"
    assert GoogleGeminiSpeechClient._normalise_language(None, "Meiteilon") == "mni"
    assert GoogleGeminiSpeechClient._normalise_language(None, "unknown language") == "unknown"


def test_normalise_audio_mime_accepts_webm_codec_parameter():
    assert (
        GoogleGeminiSpeechClient._normalise_audio_mime("audio/webm;codecs=opus")
        == "audio/webm"
    )


def test_normalise_audio_mime_rejects_unsupported_formats():
    with pytest.raises(GoogleGeminiProviderError):
        GoogleGeminiSpeechClient._normalise_audio_mime("audio/webm-malformed")


@pytest.mark.asyncio
async def test_gemini_transcription_returns_manipuri_language_code(monkeypatch):
    client = object.__new__(GoogleGeminiSpeechClient)
    captured = {}

    async def fake_generate(model, payload):
        captured["model"] = model
        captured["payload"] = payload
        return {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "transcript": "ꯃꯤꯇꯩꯂꯣꯟ",
                            "language_code": "mni-Mtei",
                            "language_name": "Meiteilon",
                        })
                    }]
                }
            }]
        }

    monkeypatch.setattr(client, "_generate", fake_generate)
    result = await client.speech_to_text(
        "manipuri.webm",
        "audio/webm;codecs=opus",
        b"fake-webm-audio",
        "mni-IN",
    )

    assert captured["model"] == MODEL_AUDIO_UNDERSTANDING
    audio_part = captured["payload"]["contents"][0]["parts"][1]["inlineData"]
    assert audio_part["mimeType"] == "audio/webm"
    assert result["language_code"] == "mni"
    assert result["transcript"] == "ꯃꯤꯇꯩꯂꯣꯟ"
    assert result["language_probability"] is None


@pytest.mark.asyncio
async def test_gemini_tts_parses_wav_audio(monkeypatch):
    client = object.__new__(GoogleGeminiSpeechClient)
    sample = _wav_sample()
    captured = {}

    async def fake_generate(model, payload):
        captured["model"] = model
        captured["payload"] = payload
        return {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "audio/wav",
                            "data": base64.b64encode(sample).decode("ascii"),
                        }
                    }]
                }
            }]
        }

    monkeypatch.setattr(client, "_generate", fake_generate)
    result = await client.text_to_speech("ꯃꯩꯇꯩꯂꯣꯟ")

    assert captured["model"] == MODEL_TEXT_TO_SPEECH
    assert captured["payload"]["generationConfig"]["responseModalities"] == ["AUDIO"]
    with wave.open(io.BytesIO(result), "rb") as audio:
        assert audio.getframerate() == 24000
        assert audio.getnchannels() == 1
        assert audio.getnframes() == 240
