from uuid import uuid4

import pytest

from app.api import documents


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("retry_token", "expected_job_id"),
    [
        (None, "ocr:{document_id}"),
        ("retry-token-123", "ocr:{document_id}:retry:retry-token-123"),
    ],
)
async def test_enqueue_ocr_job_uses_stable_or_retry_scoped_id(monkeypatch, retry_token, expected_job_id):
    observed = {}

    class FakeRedis:
        async def enqueue_job(self, function_name, *args, **kwargs):
            observed["function_name"] = function_name
            observed["args"] = args
            observed["job_id"] = kwargs.get("_job_id")

        async def aclose(self):
            observed["closed"] = True

    async def fake_create_pool(settings):
        observed["pool_created"] = True
        return FakeRedis()

    monkeypatch.setattr(documents, "create_pool", fake_create_pool)
    document_id = uuid4()
    user_id = uuid4()

    await documents._enqueue_ocr_job(
        document_id,
        user_id,
        retry_token=retry_token,
    )

    expected_job_id = expected_job_id.format(document_id=document_id)
    assert observed["function_name"] == "run_ocr"
    assert observed["args"] == (str(document_id), str(user_id))
    assert observed["job_id"] == expected_job_id
    assert observed["closed"] is True


@pytest.mark.asyncio
async def test_enqueue_ocr_job_always_closes_redis_when_enqueue_fails(monkeypatch):
    observed = {"closed": False}

    class FakeRedis:
        async def enqueue_job(self, *args, **kwargs):
            raise RuntimeError("redis unavailable")

        async def aclose(self):
            observed["closed"] = True

    async def fake_create_pool(settings):
        return FakeRedis()

    monkeypatch.setattr(documents, "create_pool", fake_create_pool)

    with pytest.raises(RuntimeError, match="redis unavailable"):
        await documents._enqueue_ocr_job(uuid4(), uuid4())

    assert observed["closed"] is True


@pytest.mark.asyncio
async def test_failed_document_retry_requires_consent_and_requeues(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from fastapi import HTTPException

    from app.core import config
    from app.models.entities import ProcessingStatus

    user_id = uuid4()
    document_id = uuid4()
    document = SimpleNamespace(
        id=document_id,
        user_id=user_id,
        original_filename="lecture.pdf",
        content_type="application/pdf",
        size_bytes=1024,
        ocr_mode="document",
        ocr_provider="google_vision",
        status=ProcessingStatus.failed,
        detected_language="en",
        language_confidence=0.9,
        error_message="Provider timeout",
        created_at=datetime.now(timezone.utc),
        ocr_text="stale partial text",
        ocr_structured='{"pages":[]}',
    )
    job = SimpleNamespace(
        document_id=document_id,
        user_id=user_id,
        job_type="ocr",
        status=ProcessingStatus.failed,
        attempts=2,
        error_message="Provider timeout",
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

    async def enqueue(document, user, *, retry_token=None):
        assert document == document_id
        assert user == user_id
        assert retry_token
        document_queue["queued"] = True

    document_queue = {"queued": False}
    monkeypatch.setattr(config.settings, "google_cloud_vision_api_key", "test-key")
    monkeypatch.setattr(documents, "_enqueue_ocr_job", enqueue)

    with pytest.raises(HTTPException) as consent_error:
        await documents.retry_document_ocr(
            document_id,
            False,
            SimpleNamespace(id=user_id),
            FakeDatabase(),
        )
    assert consent_error.value.status_code == 400

    result = await documents.retry_document_ocr(
        document_id,
        True,
        SimpleNamespace(id=user_id),
        FakeDatabase(),
    )

    assert result.status == "queued"
    assert document.status == ProcessingStatus.queued
    assert job.status == ProcessingStatus.queued
    assert job.attempts == 0
    assert document.ocr_text is None
    assert document.ocr_structured is None
    assert document.detected_language is None
    assert document_queue["queued"] is True
