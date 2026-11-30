from uuid import UUID

from arq import Retry
from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import Document, Job, ProcessingStatus
from app.services.sarvam import SarvamClient, SarvamNotConfigured, SarvamProviderError
from app.services.google_vision import GoogleVisionClient
from app.services.storage import StorageError, get_storage


async def run_ocr(ctx, document_id: str, user_id: str):
    async with SessionLocal() as db:
        document = await db.scalar(
            select(Document).where(Document.id == UUID(document_id), Document.user_id == UUID(user_id))
        )
        if not document:
            return {"status": "not_found"}
        job = await db.scalar(
            select(Job).where(
                Job.document_id == document.id,
                Job.user_id == document.user_id,
                Job.job_type == "ocr",
            )
        )
        if not job:
            return {"status": "job_not_found"}
        if document.status == ProcessingStatus.completed:
            return {"status": "already_completed"}
        document.status = ProcessingStatus.processing
        job.status = ProcessingStatus.processing
        job.attempts += 1
        await db.commit()
        try:
            content = await get_storage().get(document.storage_key)
            vision = GoogleVisionClient()
            if document.ocr_mode == "scene":
                text = await vision.extract_scene_text(
                    content, document.content_type, document.source_language
                )
            else:
                text = await vision.extract_document_text(
                    content, document.content_type, document.source_language
                )
            if not text.strip():
                raise ValueError("No readable text was found. Try a sharper image or a searchable PDF.")
            document.ocr_text = text[:100000]
            if settings.sarvam_ready:
                try:
                    prediction = await SarvamClient().detect_language(text[:1000])
                    if prediction:
                        document.detected_language, document.language_confidence = prediction
                except (SarvamNotConfigured, SarvamProviderError):
                    # OCR remains valid even when text-LID is unavailable or the script is unsupported.
                    pass
            document.status = ProcessingStatus.completed
            job.status = ProcessingStatus.completed
            job.error_message = None
            document.error_message = None
            await db.commit()
            return {"status": "completed"}
        except Exception as exc:
            message = str(exc)[:500] or "OCR processing failed"
            retryable = isinstance(exc, (StorageError, OSError, TimeoutError))
            if retryable and job.attempts < 2:
                document.status = ProcessingStatus.queued
                job.status = ProcessingStatus.queued
                document.error_message = "Temporary processing issue. Retrying automatically."
                job.error_message = document.error_message
                await db.commit()
                raise Retry(defer=5) from exc
            document.status = ProcessingStatus.failed
            document.error_message = message
            job.status = ProcessingStatus.failed
            job.error_message = message
            await db.commit()
            return {"status": "failed", "reason": message}


class WorkerSettings:
    functions = [run_ocr]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 10
    job_timeout = 300
    max_tries = 2
