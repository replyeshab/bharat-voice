
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.models.entities import User, Document, Translation
from app.schemas.documents import (
    TranslateRequest,
    TranslateResponse,
    SummarizeRequest,
    SummarizeResponse,
    TranslationHistoryItem,
)
from app.services.sarvam import (
    SarvamClient,
    SarvamNotConfigured,
    SarvamProviderError,
    TRANSLATION_LANGUAGES,
)
from app.services.summarizer import extractive_summary

router = APIRouter(prefix="/ai", tags=["language services"])


def _provider_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, SarvamNotConfigured):
        return HTTPException(503, str(exc))
    return HTTPException(502, str(exc))


@router.post("/translate", response_model=TranslateResponse)
async def translate(
    payload: TranslateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    source = payload.source_language.lower().split("-", 1)[0]
    target = payload.target_language.lower().split("-", 1)[0]
    if source not in TRANSLATION_LANGUAGES or target not in TRANSLATION_LANGUAGES:
        raise HTTPException(
            422,
            "This language pair is not currently covered by the configured Sarvam Translate model. "
            "Gondi, Mundari, Khasi, Garo and Kokborok need a separately validated model route.",
        )
    document = None
    if payload.document_id:
        document = await db.scalar(
            select(Document).where(Document.id == payload.document_id, Document.user_id == user.id)
        )
        if not document:
            raise HTTPException(404, "Document not found")
    try:
        result = await SarvamClient().translate(payload.text, source, target)
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise _provider_http_error(exc) from exc
    record = Translation(
        user_id=user.id,
        document_id=document.id if document else None,
        source_language=source,
        target_language=target,
        source_text=payload.text,
        translated_text=result,
        provider="Sarvam Translate",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return TranslateResponse(
        translated_text=result,
        provider="Sarvam Translate",
        source_language=source,
        target_language=target,
        translation_id=str(record.id),
    )


@router.get("/translations", response_model=list[TranslationHistoryItem])
async def translation_history(
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    rows = (
        await db.scalars(
            select(Translation)
            .where(Translation.user_id == user.id)
            .order_by(desc(Translation.created_at))
            .limit(limit)
            .offset(max(0, offset))
        )
    ).all()
    return [
        TranslationHistoryItem(
            id=str(row.id),
            document_id=str(row.document_id) if row.document_id else None,
            source_language=row.source_language,
            target_language=row.target_language,
            source_preview=row.source_text[:180],
            translated_preview=row.translated_text[:180],
            provider=row.provider,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/detect-language")
async def detect_language(payload: SummarizeRequest, user: User = Depends(get_current_user)):
    if len(payload.text) > 12000:
        raise HTTPException(413, "Text exceeds the 12,000 character limit")
    if not settings.sarvam_ready:
        return {"detected": False, "language": None, "confidence": None, "needs_review": True,
                "note": "SARVAM_API_KEY is not configured"}
    try:
        prediction = await SarvamClient().detect_language(payload.text)
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise _provider_http_error(exc) from exc
    if prediction is None:
        return {"detected": False, "language": None, "confidence": None, "needs_review": True,
                "note": "Text language detection is not available for this language/script"}
    code, confidence = prediction
    return {"detected": True, "language": code, "confidence": confidence, "needs_review": True,
            "note": "Sarvam text-LID does not return a confidence score; confirm the result."}


@router.post("/summarize", response_model=SummarizeResponse)
async def summarize(payload: SummarizeRequest, user: User = Depends(get_current_user)):
    if len(payload.text) > 12000:
        raise HTTPException(413, "Text exceeds the 12,000 character limit")
    if not settings.sarvam_ready:
        summary = extractive_summary(payload.text, payload.max_sentences)
        return SummarizeResponse(summary=summary, method="extractive-fallback-no-sarvam-key", is_extractive=True)
    try:
        summary = await SarvamClient().summarize(payload.text, payload.max_sentences)
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise _provider_http_error(exc) from exc
    return SummarizeResponse(summary=summary, method="sarvam-105b", is_extractive=False)


@router.post("/speech-to-text")
async def speech_to_text(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    data = await file.read(15 * 1024 * 1024 + 1)
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "Audio file exceeds the 15 MB upload limit")
    try:
        return await SarvamClient().speech_to_text(
            file.filename or "speech-upload",
            file.content_type or "application/octet-stream",
            data,
        )
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise _provider_http_error(exc) from exc


@router.post("/text-to-speech")
async def text_to_speech(
    payload: dict,
    user: User = Depends(get_current_user),
):
    text = payload.get("text")
    language = payload.get("language", "en")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(422, "text is required")
    if len(text) > 2500:
        raise HTTPException(413, "Text exceeds Sarvam Bulbul's 2,500-character limit")
    try:
        audio = await SarvamClient().text_to_speech(text, str(language))
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise _provider_http_error(exc) from exc
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
