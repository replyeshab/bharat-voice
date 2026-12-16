import pytest

from app import worker


@pytest.mark.asyncio
async def test_worker_startup_does_not_require_translation_or_other_specialist_bundles(monkeypatch):
    """A missing translation bundle must never prevent the OCR queue from starting."""
    events = []

    def record(event, **fields):
        events.append((event, fields))

    monkeypatch.setattr(worker.logger, "info", record)

    # Startup must only announce readiness. It must not resolve/download/load
    # translation, parser, vision, or tutor artifacts.
    await worker.prepare_document_intelligence_backbone({})

    assert events
    event, fields = events[-1]
    assert event == "document_worker_runtime_ready"
    assert fields["model_loading"] == "lazy_per_capability"
    assert fields["indictrans2"] == "loaded_on_demand"
    assert fields["local_learning"] == "loaded_on_demand"
    assert fields["remote_document_inference"] is False
