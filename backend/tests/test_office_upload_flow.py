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
        source_language="en",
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



@pytest.mark.asyncio
async def test_docx_upload_uses_local_parser_without_paid_ocr_consent(monkeypatch):
    from datetime import datetime, timezone
    from io import BytesIO
    from zipfile import ZipFile

    from app.api import documents as documents_api

    archive = BytesIO()
    with ZipFile(archive, "w") as office:
        office.writestr("[Content_Types].xml", "<Types/>")
        office.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Offline parsing test</w:t></w:r></w:p></w:body></w:document>",
        )
    data = archive.getvalue()
    user = SimpleNamespace(id=uuid4())

    class FakeUpload:
        filename = "lecture.docx"
        content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

        async def read(self, size):
            return data

    class FakeStorage:
        async def put(self, payload, suffix):
            assert payload == data
            assert suffix == ".docx"
            return "private/lecture.docx"

        async def delete(self, key):
            return None

    class FakeDatabase:
        def __init__(self):
            self.items = []

        async def scalar(self, statement):
            return None

        def add(self, item):
            self.items.append(item)

        async def commit(self):
            for item in self.items:
                if getattr(item, "id", None) is None:
                    item.id = uuid4()

        async def refresh(self, item):
            item.created_at = datetime.now(timezone.utc)

        async def rollback(self):
            return None

    queued = {}

    async def enqueue(document_id, user_id, *, retry_token=None):
        queued["document_id"] = document_id
        queued["user_id"] = user_id

    monkeypatch.setattr(documents_api, "get_storage", lambda: FakeStorage())
    monkeypatch.setattr(documents_api, "_enqueue_ocr_job", enqueue)

    result = await documents_api.upload_document(
        file=FakeUpload(),
        source_language="en",
        paid_ocr_consent=False,
        ocr_mode="document",
        ocr_provider="google_vision",
        idempotency_key=None,
        user=user,
        db=FakeDatabase(),
    )

    assert result.status == "queued"
    assert result.ocr_provider == "native_document"
    assert str(queued["document_id"]) == result.id
    assert queued["user_id"] == user.id
