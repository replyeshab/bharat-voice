from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api import documents
from app.models.entities import ProcessingStatus


@pytest.mark.asyncio
async def test_native_office_document_retry_needs_no_paid_ocr_consent(monkeypatch):
    user_id = uuid4()
    document_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        original_filename="lecture.pptx",
        content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        size_bytes=2048,
        ocr_mode="document",
        ocr_provider="native_document",
        status=ProcessingStatus.failed,
        detected_language=None,
        language_confidence=None,
        error_message="Temporary extraction failure",
        created_at=datetime.now(timezone.utc),
        ocr_text=None,
        ocr_structured=None,
    )
    job = SimpleNamespace(
        document_id=document_id,
        user_id=user_id,
        job_type="ocr",
        status=ProcessingStatus.failed,
        attempts=1,
        error_message="Temporary extraction failure",
    )

    class FakeDatabase:
        def __init__(self):
            self.calls = 0

        async def scalar(self, statement):
            self.calls += 1
            return document if self.calls == 1 else job

        async def commit(self):
            return None

        async def refresh(self, item):
            return None

    queued = {}

    async def enqueue(document_value, user_value, *, retry_token=None):
        queued["document_id"] = document_value
        queued["user_id"] = user_value
        queued["retry_token"] = retry_token

    monkeypatch.setattr(documents, "_enqueue_ocr_job", enqueue)

    result = await documents.retry_document_ocr(
        document_id,
        False,
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert result.status == "queued"
    assert document.status == ProcessingStatus.queued
    assert job.status == ProcessingStatus.queued
    assert queued["document_id"] == document_id
    assert queued["user_id"] == user_id
    assert queued["retry_token"]
