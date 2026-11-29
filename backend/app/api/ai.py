from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_current_user
from app.models.entities import User, Document, Translation
from app.core.database import get_db
from app.schemas.documents import TranslateRequest, TranslateResponse, SummarizeRequest, SummarizeResponse, TranslationHistoryItem
from app.services.bhashini import BhashiniClient, ProviderNotConfigured, ProviderError
from app.services.summarizer import extractive_summary

router = APIRouter(prefix="/ai", tags=["language services"])

@router.post("/translate", response_model=TranslateResponse)
async def translate(payload: TranslateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    document = None
    if payload.document_id:
        document = await db.scalar(select(Document).where(Document.id == payload.document_id, Document.user_id == user.id))
        if not document:
            raise HTTPException(404, "Document not found")
    try:
        result = await BhashiniClient().translate(payload.text, payload.source_language, payload.target_language)
    except ProviderNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    record = Translation(user_id=user.id, document_id=document.id if document else None, source_language=payload.source_language, target_language=payload.target_language, source_text=payload.text, translated_text=result, provider="BHASHINI")
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return TranslateResponse(translated_text=result, provider="BHASHINI", source_language=payload.source_language, target_language=payload.target_language, translation_id=str(record.id))

@router.get("/translations", response_model=list[TranslationHistoryItem])
async def translation_history(limit: int = 20, offset: int = 0, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    limit = max(1, min(limit, 100))
    rows = (await db.scalars(select(Translation).where(Translation.user_id == user.id).order_by(desc(Translation.created_at)).limit(limit).offset(max(0, offset)))).all()
    return [TranslationHistoryItem(id=str(row.id), document_id=str(row.document_id) if row.document_id else None, source_language=row.source_language, target_language=row.target_language, source_preview=row.source_text[:180], translated_preview=row.translated_text[:180], provider=row.provider, created_at=row.created_at) for row in rows]

@router.post("/detect-language")
async def detect_language(payload: SummarizeRequest, user: User = Depends(get_current_user)):
    if len(payload.text) > 12000:
        raise HTTPException(413, "Text exceeds the 12,000 character limit")
    try:
        prediction = await BhashiniClient().detect_language(payload.text)
    except ProviderNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    if prediction is None:
        return {"detected": False, "language": None, "confidence": None, "needs_review": True}
    code, confidence = prediction
    return {"detected": True, "language": code, "confidence": confidence, "needs_review": confidence < 0.75}

@router.post("/summarize", response_model=SummarizeResponse)
async def summarize(payload: SummarizeRequest, user: User = Depends(get_current_user)):
    if len(payload.text) > 12000:
        raise HTTPException(413, "Text exceeds the 12,000 character limit")
    summary = extractive_summary(payload.text, payload.max_sentences)
    return SummarizeResponse(summary=summary, method="extractive-leading-sentences", is_extractive=True)
