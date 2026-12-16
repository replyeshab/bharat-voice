import pytest

from app import worker
from app.worker import prepare_document_intelligence_backbone


@pytest.mark.asyncio
async def test_worker_startup_does_not_require_specialist_model_bundles(monkeypatch):
    """Queue health must not depend on optional GPU, tutor or translation artifacts."""
    events = []

    def record(event, **fields):
        events.append((event, fields))

    monkeypatch.setattr("app.worker.logger.info", record)

    await prepare_document_intelligence_backbone({})

    assert events
    event, fields = events[-1]
    assert event == "document_worker_runtime_ready"
    assert fields["model_loading"] == "lazy_per_capability"
    assert fields["local_vision"] == "optional_specialist_stage"
    assert fields["remote_document_inference"] is False


@pytest.mark.asyncio
async def test_startup_recovers_database_queued_ocr_jobs(monkeypatch):
    calls = []

    class FakeResult:
        def all(self):
            return [("document-1", "user-1"), ("document-2", "user-2")]

    class FakeDB:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def execute(self, _statement):
            return FakeResult()

    class FakeRedis:
        async def enqueue_job(self, function, document_id, user_id, **kwargs):
            calls.append((function, document_id, user_id, kwargs))
            return object()

    monkeypatch.setattr(worker, "SessionLocal", lambda: FakeDB())
    recovered = await worker.recover_queued_ocr_jobs({"redis": FakeRedis()})

    assert recovered == 2
    assert calls == [
        ("run_ocr", "document-1", "user-1", {"_job_id": "ocr:document-1"}),
        ("run_ocr", "document-2", "user-2", {"_job_id": "ocr:document-2"}),
    ]


@pytest.mark.asyncio
async def test_startup_recovery_is_safe_without_redis():
    assert await worker.recover_queued_ocr_jobs({}) == 0
