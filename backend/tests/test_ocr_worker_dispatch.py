from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.models.entities import ProcessingStatus
from app import worker


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy_provider", ["google_vision", "sarvam_vision", "bodhan", "local_ocr"])
async def test_worker_ignores_legacy_provider_and_uses_local_ocr(monkeypatch, legacy_provider):
    document = SimpleNamespace(
        id=uuid4(), user_id=uuid4(), storage_key="private/source.pdf",
        original_filename="source.pdf", content_type="application/pdf",
        source_language="auto", ocr_mode="document", ocr_provider=legacy_provider,
        status=ProcessingStatus.queued, error_message=None, ocr_text=None,
        ocr_structured=None, detected_language=None, language_confidence=None,
    )
    job = SimpleNamespace(
        document_id=document.id, user_id=document.user_id, job_type="ocr",
        status=ProcessingStatus.queued, attempts=0, error_message=None,
    )
    queries = []

    class FakeDatabase:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def scalar(self, statement):
            queries.append("query")
            return document if len(queries) == 1 else job

        async def commit(self):
            return None

    class FakeStorage:
        async def get(self, key):
            assert key == document.storage_key
            return b"file-bytes"

    class FakeLocalOCR:
        async def extract_document_async(self, *args):
            return {
                "text": "--- Page 1 ---\nবাংলা ভাষার শিক্ষামূলক পাঠ্য উপাদান এখানে লেখা রয়েছে",
                "structure": {"provider": "PaddleOCR-VL 1.8 (local, offline)", "remote_processing": False},
            }

    monkeypatch.setattr(worker, "SessionLocal", FakeDatabase)
    monkeypatch.setattr(worker, "get_storage", lambda: FakeStorage())
    monkeypatch.setattr(worker, "LocalOCRClient", FakeLocalOCR)

    result = await worker.run_ocr({}, str(document.id), str(document.user_id))

    assert result == {"status": "completed"}
    assert document.status == ProcessingStatus.completed
    assert job.status == ProcessingStatus.completed
    assert job.attempts == 1
    assert document.ocr_text.startswith("--- Page 1 ---")
    assert document.ocr_provider == "local_ocr"
    assert document.detected_language is None
    assert document.source_language == "auto"
    assert document.language_confidence is None
    assert '"remote_processing": false' in document.ocr_structured.lower()


@pytest.mark.asyncio
async def test_office_documents_continue_to_use_local_ooxml_extraction(monkeypatch):
    document = SimpleNamespace(
        id=uuid4(), user_id=uuid4(), storage_key="private/source.docx",
        original_filename="source.docx", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        source_language="en", ocr_mode="document", ocr_provider="native_document",
        status=ProcessingStatus.queued, error_message=None, ocr_text=None,
        ocr_structured=None, detected_language=None, language_confidence=None,
    )
    job = SimpleNamespace(
        document_id=document.id, user_id=document.user_id, job_type="ocr",
        status=ProcessingStatus.queued, attempts=0, error_message=None,
    )

    class FakeDatabase:
        def __init__(self):
            self.queries = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def scalar(self, statement):
            self.queries += 1
            return document if self.queries == 1 else job

        async def commit(self):
            return None

    class FakeStorage:
        async def get(self, key):
            return b"docx-bytes"

    monkeypatch.setattr(worker, "SessionLocal", FakeDatabase)
    monkeypatch.setattr(worker, "get_storage", lambda: FakeStorage())
    monkeypatch.setattr(worker, "extract_office_document_text", lambda *args: "--- Page 1 ---\nWord content")

    result = await worker.run_ocr({}, str(document.id), str(document.user_id))
    assert result == {"status": "completed"}
    assert document.ocr_text == "--- Page 1 ---\nWord content"
    assert '"remote_processing": false' in document.ocr_structured
