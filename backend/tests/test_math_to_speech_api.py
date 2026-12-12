import pytest

from app.api import ai


@pytest.mark.asyncio
async def test_math_to_speech_verbalizes_latex_and_reuses_configured_tts(monkeypatch):
    observed = {}

    async def fake_text_to_speech(payload, user):
        observed["payload"] = payload
        observed["user"] = user
        return ai.Response(
            content=b"RIFF-test-audio",
            media_type="audio/wav",
            headers={"X-Speech-Provider": "test provider"},
        )

    monkeypatch.setattr(ai, "text_to_speech", fake_text_to_speech)
    user = type("UserStub", (), {})()

    response = await ai.math_to_speech(
        ai.MathToSpeechRequest(latex=r"\frac{x+1}{y^2}", language="bn"),
        user,
    )

    assert observed["payload"]["language"] == "bn"
    assert "fraction" in observed["payload"]["text"]
    assert "over" in observed["payload"]["text"]
    assert "to the power of 2" in observed["payload"]["text"]
    assert observed["user"] is user
    assert response.media_type == "audio/wav"
    assert response.headers["X-Math-Speech"] == "notation-aware"
    assert response.body == b"RIFF-test-audio"
