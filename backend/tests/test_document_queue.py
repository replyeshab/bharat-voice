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
