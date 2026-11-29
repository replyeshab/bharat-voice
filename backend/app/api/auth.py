from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.core.dependencies import get_current_user
from app.models.entities import User
from app.schemas.auth import RegisterRequest, LoginRequest, UserResponse, PreferredLanguageUpdate
from app.services.storage import get_storage
from app.models.entities import Document

router = APIRouter(prefix="/auth", tags=["authentication"])
SESSION_COOKIE = "bv_session"

def set_session_cookie(response: Response, user: User) -> None:
    token = create_access_token(str(user.id))
    response.set_cookie(SESSION_COOKIE, token, httponly=True, secure=settings.app_env == "production", samesite="lax", max_age=settings.access_token_expire_minutes * 60, path="/")

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, response: Response, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=payload.email.lower(), full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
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

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=settings.app_env == "production", samesite="lax")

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
