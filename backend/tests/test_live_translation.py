from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from PIL import Image

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api import live_translation
from app.core import dependencies
from app.core.security import create_browser_extension_token, decode_access_token


def test_browser_extension_token_is_short_lived_and_scoped():
    token = create_browser_extension_token(str(uuid4()))
    claims = decode_access_token(token)

    assert claims["token_type"] == "browser_extension"
    assert claims["scope"] == "live-translation"
    assert claims["exp"] - claims["iat"] <= 301


def test_browser_extension_token_is_not_a_regular_session_token():
    token = create_browser_extension_token(str(uuid4()))
    claims = decode_access_token(token)

    assert claims.get("token_type", "session") != "session"


def test_normal_api_auth_rejects_browser_extension_token(monkeypatch):
    monkeypatch.setattr(
        dependencies,
        "decode_access_token",
        lambda _token: {
            "sub": str(uuid4()),
            "token_type": "browser_extension",
            "scope": "live-translation",
        },
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="extension-token")

    with pytest.raises(HTTPException) as error:
        import asyncio

        asyncio.run(dependencies.get_current_user(credentials, None, object()))

    assert error.value.status_code == 401


def test_live_translation_subprotocol_extracts_scoped_token():
    offered = "bv-live-v1, bv-token.eyJhbGciOiJIUzI1NiJ9.payload.signature"
    assert live_translation._token_from_subprotocols(offered) == (
        "eyJhbGciOiJIUzI1NiJ9.payload.signature"
    )


def test_live_translation_language_normalization():
    assert live_translation._short_language("bn-IN") == "bn"
    assert live_translation._short_language("or-IN") == "or"
    assert live_translation._short_language("unknown-language") is None


def test_provider_realtime_url_uses_16khz_saaras_v4(monkeypatch):
    monkeypatch.setattr(live_translation.settings, "sarvam_api_base_url", "https://api.sarvam.ai")
    parsed = urlsplit(live_translation._provider_realtime_url())
    query = parse_qs(parsed.query)

    assert parsed.scheme == "wss"
    assert parsed.netloc == "api.sarvam.ai"
    assert parsed.path == "/speech-to-text-realtime/ws"
    assert query["model"] == ["saaras:v4"]
    assert query["language_code"] == ["auto"]
    assert query["sample_rate"] == ["16000"]
    assert query["encoding"] == ["linear16"]


def test_visual_frame_normalization_bounds_dimensions_and_reencodes():
    source = Image.new("RGB", (1800, 1200), "white")
    buffer = BytesIO()
    source.save(buffer, format="PNG")
    source.close()

    normalized = live_translation._normalize_video_frame(buffer.getvalue())

    with Image.open(BytesIO(normalized)) as result:
        assert result.format == "JPEG"
        assert result.width <= 1280
        assert result.height <= 1280


def test_visual_frame_text_preserves_provenance_and_uncertainty():
    import json

    text = live_translation._visual_frame_text(
        json.dumps({
            "frame_summary": "A lecture slide about matrix multiplication.",
            "visible_text": ["A = BC", "dimensions must agree"],
            "equations": ["A candidate equation with an unclear subscript."],
            "diagram_description": "Two matrices feed into a multiplication block.",
            "labels": ["A", "B", "C"],
            "relationships": ["B and C combine to form A."],
            "uncertainties": ["The lower-right subscript is blurry."],
        }),
        91.8,
    )

    assert "MODEL-GENERATED AND UNVERIFIED" in text
    assert "00:01:31" in text
    assert "lower-right subscript is blurry" in text


def test_visual_frame_text_rejects_empty_or_malformed_observation():
    with pytest.raises(ValueError, match="malformed"):
        live_translation._visual_frame_text("not json", 5.0)
    with pytest.raises(ValueError, match="useful learning content"):
        live_translation._visual_frame_text("{}", 5.0)
