import json
import re
from pathlib import PurePath
from uuid import UUID, uuid4

import fitz
import structlog
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.redis import get_redis_pool
from app.models.entities import Document, Job, ProcessingStatus, User
from app.schemas.documents import DocumentResponse, JobResponse
from app.services.file_validation import inspect_file
from app.services.learning_retrieval import document_page_count
from app.services.storage import StorageError, get_storage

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


@router.get("/{document_id}/newspaper-content")
async def newspaper_content(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return owner-scoped, separated newspaper article/ad candidates."""
    document = await db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user.id,
        )
    )
    if not document:
        raise HTTPException(404, "Newspaper not found.")
    if document.status != ProcessingStatus.completed:
        raise HTTPException(409, "Wait for newspaper extraction to finish first.")
    try:
        structure = json.loads(document.ocr_structured or "{}")
    except (TypeError, json.JSONDecodeError):
        structure = {}
    newspaper = structure.get("newspaper", {}) if isinstance(structure, dict) else {}
    if not isinstance(newspaper, dict) or newspaper.get("version") != "newspaper-classifier-v1":
        raise HTTPException(
            409,
            "This newspaper was processed before content separation was available. Reprocess the PDF to separate articles from advertisements before translating.",
        )
    articles = newspaper.get("articles", [])
    articles = articles if isinstance(articles, list) else []
    editorial_text = "\n\n".join(
        f"--- Page {item.get('page', 1)} ---\n{str(item.get('text') or '').strip()}"
        for item in articles
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ).strip()
    return {
        "document_id": str(document.id),
        "classification_status": newspaper.get("status"),
        "ocr_verification": structure.get("ocr_verification", {}) if isinstance(structure, dict) else {},
        "counts": newspaper.get("counts", {}),
        "editorial_text": editorial_text[:100000],
        "articles": articles[:80],
        "advertisements": newspaper.get("advertisements", [])[:50],
        "classifieds": newspaper.get("classifieds", [])[:50],
        "advertisement_candidates": newspaper.get("advertisement_candidates", [])[:50],
        "review_blocks": newspaper.get("review_blocks", [])[:60],
        "source_ocr_unchanged": True,
    }


def _document_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=str(document.id), original_filename=document.original_filename,
        content_type=document.content_type, size_bytes=document.size_bytes,
        ocr_mode=document.ocr_mode, ocr_provider=document.ocr_provider,
        page_count=document_page_count(document.ocr_text or ""),
        status=document.status.value, source_language=document.source_language,
        detected_language=document.detected_language,
        language_confidence=document.language_confidence,
        error_message=document.error_message, created_at=document.created_at,
    )


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    source_language: str = Form(default="auto"),
    paid_ocr_consent: bool = Form(default=False),
    ocr_mode: str = Form(default="document"),
    ocr_provider: str = Form(default="local_ocr"),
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
        # Office parsing and all OCR are local; provider/consent fields are ignored
        # for backward compatibility with older clients.
        ocr_provider = "native_document"
    else:
        # No upload can select a hosted OCR provider or trigger metered processing.
        ocr_provider = "local_ocr"

    if suffix == ".pdf":
        try:
            with fitz.open(stream=data, filetype="pdf") as pdf:
                page_limit = max(1, min(int(settings.ocr_max_pages), 30))
                if pdf.page_count > page_limit:
                    raise HTTPException(
                        413,
                        f"PDF OCR is limited to {page_limit} pages on this deployment. Split the PDF into smaller files.",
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
    """Retry a failed document through the free local OCR worker."""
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
    # Legacy documents are reprocessed with the local OCR engine as well.
    if document.ocr_provider != "native_document":
        document.ocr_provider = "local_ocr"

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
