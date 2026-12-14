import re
from pathlib import PurePath
from uuid import UUID, uuid4

import fitz
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
import structlog
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.redis import get_redis_pool
from app.models.entities import Document, Job, ProcessingStatus, User
from app.schemas.documents import DocumentResponse, JobResponse
from app.services.bodhan import BODHAN_OCR_LANGUAGES
from app.services.file_validation import inspect_file
from app.services.google_vision import GOOGLE_VISION_LANGUAGES
from app.services.learning_retrieval import document_page_count
from app.services.storage import StorageError, get_storage
from app.services.sarvam import LANGUAGE_CODES

router = APIRouter(prefix="/documents", tags=["documents"])
logger = structlog.get_logger(__name__)


async def _cleanup_uploaded_object(storage, key: str) -> None:
    try:
        await storage.delete(key)
    except StorageError as exc:
        logger.error(
            "document_upload_object_cleanup_failed",
            storage_backend=settings.storage_backend,
            error=str(exc),
        )


async def _enqueue_ocr_job(
    document_id: UUID,
    user_id: UUID,
    *,
    retry_token: str | None = None,
) -> None:
    """Enqueue OCR with an idempotent initial ID or a unique explicit-retry ID."""
    job_id = f"ocr:{document_id}" if retry_token is None else f"ocr:{document_id}:retry:{retry_token}"
    redis = get_redis_pool()
    await redis.enqueue_job(
        "run_ocr",
        str(document_id),
        str(user_id),
        _job_id=job_id,
    )


def _document_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=str(document.id), original_filename=document.original_filename,
        content_type=document.content_type, size_bytes=document.size_bytes,
        ocr_mode=document.ocr_mode, ocr_provider=document.ocr_provider,
        page_count=document_page_count(document.ocr_text or ""),
        status=document.status.value, detected_language=document.detected_language,
        language_confidence=document.language_confidence,
        error_message=document.error_message, created_at=document.created_at,
    )


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    source_language: str = Form(default="en"),
    paid_ocr_consent: bool = Form(default=False),
    ocr_mode: str = Form(default="document"),
    ocr_provider: str = Form(default="google_vision"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if idempotency_key is not None:
        if len(idempotency_key) < 8 or len(idempotency_key) > 64 or not re.fullmatch(r"[A-Za-z0-9._:-]+", idempotency_key):
            raise HTTPException(400, "Idempotency-Key must be 8–64 safe characters")
        existing = await db.scalar(
            select(Document).where(
                Document.user_id == user.id,
                Document.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return _document_response(existing)

    filename = PurePath(file.filename or "upload").name[:255]
    if ocr_mode not in {"document", "scene"}:
        raise HTTPException(422, "OCR mode must be 'document' or 'scene'.")

    data = await file.read(settings.max_upload_bytes + 1)
    suffix = inspect_file(filename, file.content_type, data)
    is_office_document = suffix in {".docx", ".pptx"}

    if is_office_document:
        if ocr_mode != "document":
            raise HTTPException(422, "DOCX and PPTX uploads support document extraction only.")
        # OOXML files are parsed locally; they do not consume cloud OCR credits.
        ocr_provider = "native_document"
    else:
        if ocr_provider == "bodhan_indic_ocr":
            ocr_provider = "bodhan"
        if ocr_provider not in {"google_vision", "bodhan", "sarvam_vision"}:
            raise HTTPException(422, "Choose Sarvam Vision, Google Vision or Bodhan IndicOCR.")

        if ocr_provider == "sarvam_vision":
            if source_language not in LANGUAGE_CODES:
                raise HTTPException(422, "Sarvam Vision does not list this source language.")
            if not settings.sarvam_ready:
                raise HTTPException(503, "The selected OCR service is not available on this deployment.")
            if ocr_mode != "document":
                raise HTTPException(422, "Sarvam Vision currently uses document OCR; scene OCR remains on Google Vision.")
        elif ocr_provider == "google_vision":
            if source_language not in GOOGLE_VISION_LANGUAGES:
                raise HTTPException(
                    422,
                    "Google Cloud Vision does not list this language in its OCR language support table.",
                )
            if not settings.google_vision_ready:
                raise HTTPException(
                    503,
                    "The selected OCR service is not available on this deployment.",
                )
        else:
            if source_language not in BODHAN_OCR_LANGUAGES:
                raise HTTPException(
                    422,
                    "Bodhan IndicOCR does not list this source language in its published OCR coverage.",
                )
            if ocr_mode != "document":
                raise HTTPException(
                    422,
                    "Bodhan IndicOCR is a document OCR service. Choose Document OCR; scene OCR remains on Google Vision.",
                )
            if not settings.bodhan_api_key:
                raise HTTPException(
                    503,
                    "The selected OCR service is not available on this deployment.",
                )

        if not paid_ocr_consent:
            raise HTTPException(
                400,
                "Confirm that the selected cloud OCR provider may process this file and consume its API credits.",
            )

    if suffix == ".pdf":
        try:
            with fitz.open(stream=data, filetype="pdf") as pdf:
                if pdf.page_count > 30:
                    raise HTTPException(
                        413,
                        "PDF OCR is limited to 30 pages per upload in BharatVoice. Split the PDF into smaller files.",
                    )
        except fitz.FileDataError as exc:
            raise HTTPException(422, "The uploaded PDF could not be opened.") from exc

    try:
        # Include client construction in the guarded path: missing/invalid S3 settings
        # can fail before put() is reached.
        storage = get_storage()
        key = await storage.put(data, suffix)
    except StorageError as exc:
        logger.warning(
            "document_upload_storage_unavailable",
            storage_backend=settings.storage_backend,
            error=str(exc),
        )
        raise HTTPException(
            503,
            "Private document storage is unavailable. Check the backend storage endpoint, "
            "region, bucket and application-key permissions.",
        ) from exc
    document = Document(
        user_id=user.id, original_filename=filename, storage_key=key,
        idempotency_key=idempotency_key,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(data), status=ProcessingStatus.queued, source_language=source_language,
        ocr_mode=ocr_mode, ocr_provider=ocr_provider,
    )
    job = Job(user_id=user.id, document=document, job_type="ocr", status=ProcessingStatus.queued)
    db.add(document)
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await _cleanup_uploaded_object(storage, key)
        if idempotency_key:
            existing = await db.scalar(
                select(Document).where(
                    Document.user_id == user.id,
                    Document.idempotency_key == idempotency_key,
                )
            )
            if existing:
                return _document_response(existing)
        raise HTTPException(409, "A duplicate upload request was detected")
    except Exception:
        # Do not leave an unreferenced object in B2 if the database transaction fails.
        await db.rollback()
        await _cleanup_uploaded_object(storage, key)
        raise

    await db.refresh(document)
    try:
        await _enqueue_ocr_job(document.id, user.id)
    except Exception:
        document.status = ProcessingStatus.failed
        document.error_message = (
            "The OCR queue is unavailable. Your source file is retained; retry the upload later."
        )
        job.status = ProcessingStatus.failed
        job.error_message = document.error_message
        await db.commit()
        # Keep the retained source discoverable so the learner can retry from the library.
        return _document_response(document)

    return _document_response(document)



@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_document_ocr(
    document_id: UUID,
    paid_ocr_consent: bool = Form(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Explicitly retry a failed OCR job after fresh confirmation of metered processing."""
    document = await db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user.id,
        )
    )
    if not document:
        raise HTTPException(404, "Document not found.")
    if document.status != ProcessingStatus.failed:
        raise HTTPException(409, "Only a failed document can be retried.")
    if document.ocr_provider != "native_document" and not paid_ocr_consent:
        raise HTTPException(
            400,
            "Confirm that the selected cloud OCR provider may process this file and consume API credits.",
        )

    if document.ocr_provider == "google_vision" and not settings.google_vision_ready:
        raise HTTPException(503, "The selected OCR service is not available on this deployment.")
    if document.ocr_provider == "sarvam_vision" and not settings.sarvam_ready:
        raise HTTPException(503, "The selected OCR service is not available on this deployment.")
    if document.ocr_provider == "bodhan" and not settings.bodhan_api_key:
        raise HTTPException(503, "The selected OCR service is not available on this deployment.")
    if document.ocr_provider not in {"google_vision", "sarvam_vision", "bodhan", "native_document"}:
        raise HTTPException(422, "This document uses an unsupported OCR provider.")

    job = await db.scalar(
        select(Job).where(
            Job.document_id == document.id,
            Job.user_id == user.id,
            Job.job_type == "ocr",
        )
    )
    if not job:
        raise HTTPException(409, "The original OCR job record is missing. Please upload the source again.")

    document.status = ProcessingStatus.queued
    document.error_message = None
    document.ocr_text = None
    document.ocr_structured = None
    document.detected_language = None
    document.language_confidence = None
    job.status = ProcessingStatus.queued
    job.error_message = None
    job.attempts = 0
    await db.commit()
    await db.refresh(document)

    retry_token = uuid4().hex
    try:
        await _enqueue_ocr_job(document.id, user.id, retry_token=retry_token)
    except Exception as exc:
        document.status = ProcessingStatus.failed
        document.error_message = "The OCR queue is unavailable. Your source file is retained; try again later."
        job.status = ProcessingStatus.failed
        job.error_message = document.error_message
        await db.commit()
        raise HTTPException(503, document.error_message) from exc

    return _document_response(document)


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    limit: int = 20, offset: int = 0,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    rows = (await db.scalars(
        select(Document).where(Document.user_id == user.id)
        .order_by(desc(Document.created_at)).limit(limit).offset(max(0, offset))
    )).all()
    return [_document_response(d) for d in rows]


@router.get("/{document_id}")
async def get_document(
    document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    document = await db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if not document:
        raise HTTPException(404, "Document not found")
    return {
        "id": str(document.id), "filename": document.original_filename,
        "status": document.status.value, "ocr_text": document.ocr_text,
        "source_language": document.source_language,
        "ocr_provider": document.ocr_provider,
        "detected_language": document.detected_language,
        "language_confidence": document.language_confidence,
        "error_message": document.error_message,
    }


@router.get("/{document_id}/jobs", response_model=list[JobResponse])
async def get_document_jobs(
    document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    document = await db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if not document:
        raise HTTPException(404, "Document not found")
    jobs = (await db.scalars(
        select(Job).where(Job.document_id == document_id, Job.user_id == user.id)
        .order_by(desc(Job.created_at))
    )).all()
    return [
        JobResponse(
            id=str(j.id), document_id=str(j.document_id), job_type=j.job_type,
            status=j.status.value, attempts=j.attempts, error_message=j.error_message,
        ) for j in jobs
    ]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    document = await db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user.id)
    )
    if not document:
        raise HTTPException(404, "Document not found")
    await get_storage().delete(document.storage_key)
    await db.delete(document)
    await db.commit()
