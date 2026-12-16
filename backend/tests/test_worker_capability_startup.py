import pytest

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
