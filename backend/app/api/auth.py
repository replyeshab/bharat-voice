import hashlib
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_browser_extension_token,
    hash_password,
    verify_password,
)
from app.core.dependencies import get_current_user
from app.models.entities import Document, PasswordResetToken, User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    PreferredLanguageUpdate,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)
from app.services.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])
SESSION_COOKIE = "bv_session"
PASSWORD_RESET_MINUTES = 30
GENERIC_RESET_MESSAGE = "If an account exists for that address, a password-reset link will be sent."


def set_session_cookie(response: Response, user: User) -> None:
    token = create_access_token(str(user.id))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


async def send_password_reset_email(email: str, full_name: str, reset_url: str) -> None:
    if not settings.password_reset_email_ready:
        raise HTTPException(
            status_code=503,
            detail="Password-reset email is not configured on this deployment. Add RESEND_API_KEY and RESET_EMAIL_FROM in Render.",
        )

    safe_name = html.escape(full_name or "there")
    safe_url = html.escape(reset_url, quote=True)
    payload = {
        "from": settings.reset_email_from,
        "to": [email],
        "subject": "Reset your Bharat Voice password",
        "html": (
            f"<div style='font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#21171b'>"
            f"<p>Hello {safe_name},</p><h2>Reset your Bharat Voice password</h2>"
            f"<p>We received a request to reset the password for your account. "
            f"This link expires in {PASSWORD_RESET_MINUTES} minutes and can be used once.</p>"
            f"<p><a href='{safe_url}' style='display:inline-block;padding:13px 19px;"
            f"background:#b71934;color:#fff;text-decoration:none;border-radius:8px'>Reset password</a></p>"
            f"<p>If you did not request this, you can ignore this email. Your password will not change.</p>"
            f"<p style='color:#81767b;font-size:12px'>Bharat Voice · Language should never be the barrier.</p></div>"
        ),
        "text": (
            f"Hello {full_name or 'there'},\n\nUse this one-time link to reset your Bharat Voice password: "
            f"{reset_url}\n\nThe link expires in {PASSWORD_RESET_MINUTES} minutes. "
            "If you did not request this, ignore this email."
        ),
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json=payload,
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="The recovery email could not be sent. Check the verified sender domain and Resend configuration.",
        ) from exc


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, response: Response, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(409, "An account with this email already exists")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    set_session_cookie(response, user)
    return UserResponse(id=str(user.id), email=user.email, full_name=user.full_name, preferred_language=user.preferred_language)


@router.post("/login", response_model=UserResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    set_session_cookie(response, user)
    return UserResponse(id=str(user.id), email=user.email, full_name=user.full_name, preferred_language=user.preferred_language)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(payload: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    # Check configuration before looking up the address, so missing email setup does not
    # create an account-enumeration side channel.
    if not settings.password_reset_email_ready:
        raise HTTPException(
            status_code=503,
            detail="Password-reset email is not configured yet. The service owner must configure Resend in Render.",
        )

    user = await db.scalar(
        select(User)
        .where(User.email == payload.email.lower(), User.is_active.is_(True))
        .with_for_update()
    )
    if not user:
        return {"message": GENERIC_RESET_MESSAGE}

    now = datetime.now(timezone.utc)
    recent_requests = await db.scalar(
        select(func.count(PasswordResetToken.id)).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at >= now - timedelta(hours=1),
        )
    )
    # Keep the response identical for existing and unknown accounts. The user-row
    # lock serializes concurrent requests for this address before this limit check.
    if int(recent_requests or 0) >= 3:
        return {"message": GENERIC_RESET_MESSAGE}

    # Keep short-lived request history so the per-account limit cannot be bypassed
    # by deleting earlier outstanding reset tokens.
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at < now - timedelta(days=1),
        )
    )
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    token_record = PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + timedelta(minutes=PASSWORD_RESET_MINUTES),
    )
    db.add(token_record)
    # Persist the request before network delivery so repeated failed email attempts
    # still count toward the per-account hourly limit.
    await db.commit()

    # URL fragments are not included in HTTP requests, proxy logs or referrer headers.
    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password#token={quote(raw_token, safe='')}"
    try:
        await send_password_reset_email(user.email, user.full_name, reset_url)
    except HTTPException as exc:
        token_record.used_at = now
        await db.commit()
        # Do not distinguish a provider delivery failure for a registered address
        # from the normal response for an unknown address.
        logger.warning(
            "password_reset_email_delivery_failed",
            extra={"status_code": exc.status_code},
        )
        return {"message": GENERIC_RESET_MESSAGE}

    return {"message": GENERIC_RESET_MESSAGE}


@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    token_record = await db.scalar(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .with_for_update()
    )
    if not token_record:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired. Request a new one.")

    user = await db.scalar(select(User).where(User.id == token_record.user_id, User.is_active.is_(True)))
    if not user:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired. Request a new one.")

    user.password_hash = hash_password(payload.password)
    user.password_changed_at = now
    token_record.used_at = now
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != token_record.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    await db.commit()
    return {"message": "Your password has been updated. Please sign in with your new password."}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=settings.app_env == "production", samesite="lax")


@router.post("/extension-token")
async def create_extension_token(user: User = Depends(get_current_user)):
    """Issue a five-minute token scoped only to the browser live-translation WebSocket."""
    return {
        "token": create_browser_extension_token(str(user.id)),
        "expires_in": 300,
        "scope": "live-translation",
    }


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return UserResponse(id=str(user.id), email=user.email, full_name=user.full_name, preferred_language=user.preferred_language)


@router.patch("/me", response_model=UserResponse)
async def update_profile(payload: PreferredLanguageUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user.preferred_language = payload.preferred_language
    await db.commit()
    await db.refresh(user)
    return UserResponse(id=str(user.id), email=user.email, full_name=user.full_name, preferred_language=user.preferred_language)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(response: Response, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    documents = (await db.scalars(select(Document).where(Document.user_id == user.id))).all()
    storage = get_storage()
    for document in documents:
        await storage.delete(document.storage_key)
    await db.delete(user)
    await db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=settings.app_env == "production", samesite="lax")
