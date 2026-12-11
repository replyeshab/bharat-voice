from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.entities import User

bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session_cookie: str | None = Cookie(default=None, alias="bv_session"),
    db: AsyncSession = Depends(get_db),
) -> User:
    token = credentials.credentials if credentials else session_cookie
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_access_token(token)
        if payload.get("token_type", "session") != "session":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This token is not a web session")
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from None

    user = await db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found or disabled")

    if user.password_changed_at is not None:
        issued_at = payload.get("iat")
        try:
            issued_datetime = datetime.fromtimestamp(float(issued_at), tz=timezone.utc)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired after password change") from None
        changed_at = user.password_changed_at
        if changed_at.tzinfo is None:
            changed_at = changed_at.replace(tzinfo=timezone.utc)
        if issued_datetime < changed_at:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired after password change")

    return user
