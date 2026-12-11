from app.core.security import create_browser_extension_token, decode_access_token


def test_browser_extension_token_is_short_lived_and_scoped():
    token = create_browser_extension_token("12345678-1234-5678-1234-567812345678")
    claims = decode_access_token(token)

    assert claims["sub"] == "12345678-1234-5678-1234-567812345678"
    assert claims["token_type"] == "browser_extension"
    assert claims["scope"] == "live-translation"
    assert claims["exp"] - claims["iat"] <= 301


def test_extension_token_is_not_a_regular_session_token():
    token = create_browser_extension_token("12345678-1234-5678-1234-567812345678")
    claims = decode_access_token(token)

    assert claims.get("token_type", "session") != "session"
