import re
from pathlib import PurePath
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from arq import create_pool
from arq.connections import RedisSettings
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.entities import Document, Job, User, ProcessingStatus
from app.schemas.documents import DocumentResponse, JobResponse
from app.services.file_validation import inspect_file
from app.services.storage import get_storage
from app.services.ocr import TESSERACT_LANG, available_ocr_languages

router = APIRouter(prefix="/documents", tags=["documents"])

@router.post("", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(file: UploadFile = File(...), source_language: str = Form(default="en"), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if idempotency_key is not None:
        if len(idempotency_key) < 8 or len(idempotency_key) > 64 or not re.fullmatch(r"[A-Za-z0-9._:-]+", idempotency_key):
            raise HTTPException(400, "Idempotency-Key must be 8–64 safe characters")
        existing = await db.scalar(select(Document).where(Document.user_id == user.id, Document.idempotency_key == idempotency_key))
        if existing:
            return DocumentResponse(id=str(existing.id), original_filename=existing.original_filename, content_type=existing.content_type, size_bytes=existing.size_bytes, status=existing.status.value, detected_language=existing.detected_language, language_confidence=existing.language_confidence, error_message=existing.error_message, created_at=existing.created_at)
    filename = PurePath(file.filename or "upload").name[:255]
    if source_language not in TESSERACT_LANG:
        raise HTTPException(422, "This source language does not have an OCR mapping in this release")
    installed = available_ocr_languages()
    if TESSERACT_LANG[source_language] not in installed:
        raise HTTPException(422, "OCR is not configured for the selected language on this server")
    data = await file.read(settings.max_upload_bytes + 1)
    suffix = inspect_file(filename, file.content_type, data)
    storage = get_storage()
    key = await storage.put(data, suffix)
    document = Document(user_id=user.id, original_filename=filename, storage_key=key, idempotency_key=idempotency_key, content_type=file.content_type or "application/octet-stream", size_bytes=len(data), status=ProcessingStatus.queued, source_language=source_language)
    job = Job(user_id=user.id, document=document, job_type="ocr", status=ProcessingStatus.queued)
    db.add(document)
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await storage.delete(key)
        if idempotency_key:
            existing = await db.scalar(select(Document).where(Document.user_id == user.id, Document.idempotency_key == idempotency_key))
            if existing:
                return DocumentResponse(id=str(existing.id), original_filename=existing.original_filename, content_type=existing.content_type, size_bytes=existing.size_bytes, status=existing.status.value, detected_language=existing.detected_language, language_confidence=existing.language_confidence, error_message=existing.error_message, created_at=existing.created_at)
        raise HTTPException(409, "A duplicate upload request was detected")
    await db.refresh(document)
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job("run_ocr", str(document.id), str(user.id), _job_id=f"ocr-{document.id}")
        finally:
            await pool.aclose()
    except Exception as exc:
        document.status = ProcessingStatus.failed
        document.error_message = "Processing queue unavailable. Check Redis and retry the upload."
        job.status = ProcessingStatus.failed
        job.error_message = document.error_message
        await db.commit()
        raise HTTPException(503, document.error_message) from exc
    return DocumentResponse(id=str(document.id), original_filename=document.original_filename, content_type=document.content_type, size_bytes=document.size_bytes, status=document.status.value, detected_language=document.detected_language, language_confidence=document.language_confidence, error_message=document.error_message, created_at=document.created_at)

@router.get("", response_model=list[DocumentResponse])
async def list_documents(limit: int = 20, offset: int = 0, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    limit = max(1, min(limit, 100))
    rows = (await db.scalars(select(Document).where(Document.user_id == user.id).order_by(desc(Document.created_at)).limit(limit).offset(max(0, offset)))).all()
    return [DocumentResponse(id=str(d.id), original_filename=d.original_filename, content_type=d.content_type, size_bytes=d.size_bytes, status=d.status.value, detected_language=d.detected_language, language_confidence=d.language_confidence, error_message=d.error_message, created_at=d.created_at) for d in rows]

@router.get("/{document_id}")
async def get_document(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    document = await db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not document:
        raise HTTPException(404, "Document not found")
    return {"id": str(document.id), "filename": document.original_filename, "status": document.status.value, "ocr_text": document.ocr_text, "source_language": document.source_language, "detected_language": document.detected_language, "language_confidence": document.language_confidence, "error_message": document.error_message}

@router.get("/{document_id}/jobs", response_model=list[JobResponse])
async def get_document_jobs(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    document = await db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not document:
        raise HTTPException(404, "Document not found")
    jobs = (await db.scalars(select(Job).where(Job.document_id == document_id, Job.user_id == user.id).order_by(desc(Job.created_at)))).all()
    return [JobResponse(id=str(j.id), document_id=str(j.document_id), job_type=j.job_type, status=j.status.value, attempts=j.attempts, error_message=j.error_message) for j in jobs]

@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    document = await db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user.id))
    if not document:
        raise HTTPException(404, "Document not found")
    await get_storage().delete(document.storage_key)
    await db.delete(document)
    await db.commit()
