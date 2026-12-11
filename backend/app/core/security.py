from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings

password_hash = PasswordHasher()  # Argon2id by default
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return password_hash.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError, ValueError):
        return False


def create_access_token(subject: str) -> str:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)
    # Keep iat as a fractional NumericDate so sessions issued just after a password
    # reset are not confused with older tokens issued in the same whole second.
    return jwt.encode(
        {"sub": subject, "exp": expires, "iat": now.timestamp()},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def create_browser_extension_token(subject: str, ttl_seconds: int = 300) -> str:
    """Create a short-lived token scoped exclusively to the browser live-translation socket."""
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": subject,
            "exp": now + timedelta(seconds=ttl_seconds),
            "iat": now.timestamp(),
            "token_type": "browser_extension",
            "scope": "live-translation",
        },
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
