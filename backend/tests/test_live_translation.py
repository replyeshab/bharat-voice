from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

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
