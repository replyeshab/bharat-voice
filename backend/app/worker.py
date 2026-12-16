import asyncio
import json
import time
from uuid import UUID

import structlog
from arq import Retry
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.redis import get_arq_redis_settings
from app.models.entities import Document, Job, ProcessingStatus, VideoDubbingProject
from app.services.local_language_detection import detect_document_language
from app.services.office_documents import extract_office_document_text
from app.services.sarvam_dubbing import (
    DubbingProviderError,
    SarvamDubbingClient,
    normalize_dubbing_language,
)
from app.services.storage import StorageError, get_storage


logger = structlog.get_logger(__name__)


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
        known_model_errors: tuple[type[BaseException], ...] = ()
        try:
            # Load the OCR stack only when an OCR job is consumed, not when ARQ boots.
            from app.services.local_document_parser import LocalDocumentParserError
            from app.services.local_learning_assistant import LocalLearningModelError
            from app.services.local_ocr import LocalOCRClient
            from app.services.local_translation import LocalTranslationError
            from app.services.model_artifacts import ModelArtifactError

            known_model_errors = (
                LocalDocumentParserError,
                LocalLearningModelError,
                LocalTranslationError,
                ModelArtifactError,
            )
            content = await get_storage().get(document.storage_key)
            if document.ocr_provider == "native_document":
                text = extract_office_document_text(document.original_filename, content)
                document.ocr_structured = json.dumps(
                    {
                        "format": document.original_filename.rsplit(".", 1)[-1].lower(),
                        "extraction": "local_ooxml",
                        "pagination": "slide-based" if document.original_filename.lower().endswith(".pptx") else "flow-layout",
                        "remote_processing": False,
                    },
                    ensure_ascii=False,
                )
            else:
                # All legacy provider selections are ignored. Documents always use
                # the required local PaddleOCR-VL + local vision pipeline.
                parsed = await LocalOCRClient().extract_document_async(
                    content,
                    document.original_filename,
                    document.content_type,
                    document.source_language,
                )
                text = parsed["text"]
                document.ocr_structured = json.dumps(parsed["structure"], ensure_ascii=False)
                document.ocr_provider = "local_ocr"
                if (document.source_language or "").lower() in {"", "auto", "unknown"}:
                    language_result = detect_document_language(text)
                    language_code = language_result.get("language")
                    document.detected_language = language_code
                    if language_code:
                        document.source_language = language_code
                    document.language_confidence = language_result.get("confidence")
                else:
                    # Store the confirmed language separately from model confidence.
                    document.detected_language = document.source_language
                    document.language_confidence = None
            if not text.strip():
                raise ValueError("No readable text was found. Try a sharper image or a searchable PDF.")
            document.ocr_text = text[:100000]
            document.status = ProcessingStatus.completed
            job.status = ProcessingStatus.completed
            job.error_message = None
            document.error_message = None
            await db.commit()
            return {"status": "completed"}
        except Exception as exc:
            logger.error(
                "ocr_job_failed",
                provider=document.ocr_provider,
                error_type=type(exc).__name__,
                storage_error=str(exc) if isinstance(exc, StorageError) else None,
            )
            retryable = isinstance(exc, (StorageError, OSError, TimeoutError))
            if retryable and job.attempts < 2:
                document.status = ProcessingStatus.queued
                job.status = ProcessingStatus.queued
                document.error_message = "Temporary processing issue. Retrying automatically."
                job.error_message = document.error_message
                await db.commit()
                raise Retry(defer=5) from exc
            safe_message = (
                "Document processing could not finish because its required local parser model "
                "is missing, incompatible, or exceeded worker resources. Check the parser "
                "bundle and worker memory, then retry."
                if isinstance(exc, known_model_errors)
                else "OCR processing failed. Try again with a clearer file or contact support."
            )
            document.status = ProcessingStatus.failed
            document.error_message = safe_message
            job.status = ProcessingStatus.failed
            job.error_message = safe_message
            await db.commit()
            return {"status": "failed", "reason": safe_message}





async def run_video_dubbing(ctx, project_id: str, user_id: str):
    """Process one video dub and persist private exports; never auto-retry billable jobs."""
    async with SessionLocal() as db:
        project = await db.scalar(
            select(VideoDubbingProject).where(
                VideoDubbingProject.id == UUID(project_id),
                VideoDubbingProject.user_id == UUID(user_id),
            )
        )
        if not project:
            return {"status": "not_found"}
        if project.status == "completed":
            return {"status": "already_completed"}
        if project.provider_job_id:
            # A provider job may already be billable. Avoid creating a second job on retry.
            return {"status": "provider_job_already_created"}

        try:
            client = SarvamDubbingClient()
            media = await get_storage().get(project.source_storage_key)
            job_id, upload_url = await client.create_job(
                source_language=project.source_language,
                target_language=project.target_language,
                filename=project.original_filename,
            )
            project.provider_job_id = job_id
            project.status = "uploading"
            project.progress = 5
            project.current_step = "Uploading source video"
            await db.commit()

            await client.upload_media(upload_url, media, project.content_type)
            await client.start_job(job_id)
            project.status = "processing"
            project.progress = 10
            project.current_step = "Dubbing video"
            await db.commit()

            terminal = {"completed", "partial_failure", "failed", "deleted"}
            deadline = time.monotonic() + 3600
            provider_state = "queued"
            while time.monotonic() < deadline:
                live = await client.get_live_status(job_id)
                data = live.get("data") if isinstance(live.get("data"), dict) else {}
                provider_state = str(data.get("status") or "in_progress")
                progress = data.get("progress")
                if isinstance(progress, (int, float)):
                    project.progress = max(10, min(int(progress), 94))
                project.current_step = str(data.get("current_step_label") or "Processing video")[:120]
                await db.commit()
                if provider_state in terminal:
                    break
                await asyncio.sleep(15)
            else:
                raise TimeoutError("The video dubbing job exceeded its processing window.")

            if provider_state in {"failed", "deleted"}:
                raise DubbingProviderError("Sarvam could not complete this video. Check the file and try again.")

            export_deadline = time.monotonic() + 900
            video_url = None
            subtitle_url = None
            while time.monotonic() < export_deadline:
                status_payload = await client.get_export_status(job_id)
                status_data = status_payload.get("data") if isinstance(status_payload.get("data"), dict) else {}
                exports = status_data.get("exports")
                if isinstance(exports, list):
                    for item in exports:
                        if not isinstance(item, dict):
                            continue
                        if item.get("target_language") != normalize_dubbing_language(project.target_language):
                            continue
                        if item.get("status") != "completed" or item.get("is_stale") is True:
                            continue
                        download_url = item.get("download_url")
                        if not isinstance(download_url, str) or not download_url:
                            continue
                        if item.get("export_type") == "video":
                            video_url = download_url
                        elif item.get("export_type") == "srt":
                            subtitle_url = download_url
                if video_url:
                    break
                await asyncio.sleep(10)

            if not video_url:
                raise DubbingProviderError("Sarvam finished processing but the dubbed video export was not ready.")

            dubbed_video = await client.download_export(video_url)
            project.dubbed_storage_key = await get_storage().put(dubbed_video, ".mp4")
            if subtitle_url:
                try:
                    subtitles = await client.download_export(subtitle_url)
                    project.subtitle_storage_key = await get_storage().put(subtitles, ".srt")
                except DubbingProviderError:
                    # Video is the required deliverable; subtitles are an optional companion export.
                    project.subtitle_storage_key = None

            project.status = "completed"
            project.progress = 100
            project.current_step = "Ready to download"
            project.error_message = None
            await db.commit()
            return {"status": "completed", "provider_job_id": job_id}

        except Exception as exc:
            logger.error(
                "video_dubbing_job_failed",
                error_type=type(exc).__name__,
            )
            safe_message = "Video dubbing could not be completed. Please try again later."
            project.status = "failed"
            project.error_message = safe_message
            project.current_step = "Failed"
            await db.commit()
            return {"status": "failed", "reason": safe_message}


async def recover_queued_ocr_jobs(ctx) -> int:
    """Re-publish DB-queued OCR jobs after Redis loss or an interrupted enqueue.

    The database is the durable source of truth. ARQ job IDs make this operation
    idempotent: an already-enqueued job is left untouched.
    """
    redis = ctx.get("redis")
    if redis is None:
        logger.warning("ocr_queue_recovery_skipped", reason="worker_redis_unavailable")
        return 0

    async with SessionLocal() as db:
        pending = (
            await db.execute(
                select(Document.id, Document.user_id)
                .join(
                    Job,
                    (Job.document_id == Document.id)
                    & (Job.user_id == Document.user_id),
                )
                .where(
                    Document.status == ProcessingStatus.queued,
                    Job.status == ProcessingStatus.queued,
                    Job.job_type == "ocr",
                )
                .order_by(Job.created_at.asc())
            )
        ).all()

    recovered = 0
    for document_id, user_id in pending:
        try:
            queued_job = await redis.enqueue_job(
                "run_ocr",
                str(document_id),
                str(user_id),
                _job_id=f"ocr:{document_id}",
            )
            if queued_job is not None:
                recovered += 1
        except Exception as exc:
            # Do not block worker startup because one stale row cannot be republished.
            logger.warning(
                "ocr_queue_recovery_item_failed",
                document_id=str(document_id),
                error_type=type(exc).__name__,
            )

    logger.info("ocr_queue_recovery_finished", pending=len(pending), enqueued=recovered)
    return recovered


async def prepare_document_intelligence_backbone(ctx):
    """Start the queue worker without eagerly downloading/loading every specialist model.

    Each capability resolves and validates its own local model only when a job needs it.
    This keeps API/queue availability independent from optional GPU, tutor and translation
    bundles. Before accepting work, restore DB-queued OCR jobs that may have been lost
    during a Redis restart or an API/worker interruption.
    """
    try:
        await recover_queued_ocr_jobs(ctx)
    except Exception as exc:
        # Redis/DB recovery is best-effort; ARQ must still start and expose its health key.
        logger.warning(
            "ocr_queue_recovery_unavailable",
            error_type=type(exc).__name__,
        )

    logger.info(
        "document_worker_runtime_ready",
        model_loading="lazy_per_capability",
        document_parser="required_for_pdf_and_image_jobs",
        local_vision="optional_specialist_stage",
        local_learning="loaded_on_demand",
        indictrans2="loaded_on_demand",
        remote_document_inference=False,
    )


class WorkerSettings:
    on_startup = prepare_document_intelligence_backbone
    functions = [run_ocr, run_video_dubbing]
    redis_settings = get_arq_redis_settings()
    health_check_key = "bharatvoice:arq:worker-health"
    health_check_interval = 30
    max_jobs = 1
    job_timeout = 4800
    max_tries = 2