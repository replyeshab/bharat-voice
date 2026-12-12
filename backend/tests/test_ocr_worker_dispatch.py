from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core import config
from app.models.entities import ProcessingStatus
from app import worker


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "ocr_mode"),
    [
        ("google_vision", "document"),
        ("google_vision", "scene"),
        ("bodhan", "document"),
        ("sarvam_vision", "document"),
        ("native_document", "document"),
    ],
)
async def test_ocr_worker_dispatches_selected_provider(monkeypatch, provider, ocr_mode):
    document = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        storage_key="private/source.pdf",
        original_filename="source.pdf",
        content_type="application/pdf",
        source_language="en",
        ocr_mode=ocr_mode,
        ocr_provider=provider,
        status=ProcessingStatus.queued,
        error_message=None,
        ocr_text=None,
        ocr_structured=None,
        detected_language=None,
        language_confidence=None,
    )
    job = SimpleNamespace(
        document_id=document.id,
        user_id=document.user_id,
        job_type="ocr",
        status=ProcessingStatus.queued,
        attempts=0,
        error_message=None,
    )
    calls = []

    class FakeDatabase:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def scalar(self, statement):
            if not calls:
                calls.append("document-query")
                return document
            return job

        async def commit(self):
            return None

    class FakeStorage:
        async def get(self, key):
            assert key == document.storage_key
            return b"source-bytes"

    class FakeGoogleVision:
        async def extract_document_text(self, *args):
            calls.append("google-document")
            return "Google Vision text"

        async def extract_scene_text(self, *args):
            calls.append("google-scene")
            return "Google Vision scene text"

    class FakeBodhan:
        async def extract_document_text(self, *args):
            calls.append("bodhan")
            return "Bodhan OCR text"

    class FakeSarvamDocumentAI:
        async def parse_document(self, *args):
            calls.append("sarvam-vision")
            return {"text": "Sarvam layout-aware text", "structure": {"pages": []}}

    def fake_extract_office(filename, data):
        calls.append("native-office")
        return "--- Page 1 ---\\nExtracted slide or Word text"

    monkeypatch.setattr(worker, "SessionLocal", FakeDatabase)
    monkeypatch.setattr(worker, "get_storage", lambda: FakeStorage())
    monkeypatch.setattr(worker, "GoogleVisionClient", FakeGoogleVision)
    monkeypatch.setattr(worker, "BodhanClient", FakeBodhan)
    monkeypatch.setattr(worker, "SarvamDocumentAIClient", FakeSarvamDocumentAI)
    monkeypatch.setattr(worker, "extract_office_document_text", fake_extract_office)
    monkeypatch.setattr(config.settings, "sarvam_api_key", None)

    result = await worker.run_ocr({}, str(document.id), str(document.user_id))

    assert result == {"status": "completed"}
    assert document.status == ProcessingStatus.completed
    assert job.status == ProcessingStatus.completed
    assert job.attempts == 1
    if provider == "google_vision" and ocr_mode == "document":
        assert document.ocr_text == "Google Vision text"
        assert "google-document" in calls
    elif provider == "google_vision":
        assert document.ocr_text == "Google Vision scene text"
        assert "google-scene" in calls
    elif provider == "bodhan":
        assert document.ocr_text == "Bodhan OCR text"
        assert "bodhan" in calls
    elif provider == "sarvam_vision":
        assert document.ocr_text == "Sarvam layout-aware text"
        assert document.ocr_structured == '{"pages": []}'
        assert "sarvam-vision" in calls
    else:
        assert document.ocr_text == "--- Page 1 ---\\nExtracted slide or Word text"
        assert '"extraction": "local_ooxml"' in document.ocr_structured
        assert "native-office" in calls
