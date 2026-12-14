from io import BytesIO
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from app.core.config import settings
from app.services import storage as storage_module
from app.services.storage import S3Storage, StorageError


@pytest.fixture
def s3_client(monkeypatch):
    monkeypatch.setattr(settings, "s3_endpoint_url", "https://s3.eu-central-003.backblazeb2.com")
    monkeypatch.setattr(settings, "s3_region", "eu-central-003")
    monkeypatch.setattr(settings, "s3_bucket", "bharatvoice-private")
    monkeypatch.setattr(settings, "s3_access_key_id", "test-access-key")
    monkeypatch.setattr(settings, "s3_secret_access_key", "test-secret-key")
    monkeypatch.setattr(settings, "s3_use_path_style", True)

    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.setattr(storage_module.boto3, "client", factory)
    return client, factory


@pytest.mark.asyncio
async def test_s3_storage_put_get_delete_round_trip(s3_client):
    client, factory = s3_client
    client.get_object.return_value = {"Body": BytesIO(b"document-bytes")}

    storage = S3Storage()
    key = await storage.put(b"document-bytes", ".PDF")

    assert key.startswith("private/")
    assert key.endswith(".pdf")
    client.put_object.assert_called_once()
    put_args = client.put_object.call_args.kwargs
    assert put_args["Bucket"] == "bharatvoice-private"
    assert put_args["Key"] == key
    assert put_args["Body"] == b"document-bytes"
    assert put_args["ServerSideEncryption"] == "AES256"

    assert await storage.get(key) == b"document-bytes"
    client.get_object.assert_called_once_with(Bucket="bharatvoice-private", Key=key)

    await storage.delete(key)
    client.delete_object.assert_called_once_with(Bucket="bharatvoice-private", Key=key)

    client_args = factory.call_args.kwargs
    assert client_args["endpoint_url"] == "https://s3.eu-central-003.backblazeb2.com"
    assert client_args["region_name"] == "eu-central-003"
    assert client_args["config"].s3["addressing_style"] == "path"


@pytest.mark.asyncio
async def test_s3_put_maps_provider_rejection_to_safe_storage_error(s3_client):
    client, _ = s3_client
    client.put_object.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "secret diagnostic"}},
        "PutObject",
    )

    with pytest.raises(StorageError, match="AccessDenied"):
        await S3Storage().put(b"document-bytes", ".pdf")


@pytest.mark.asyncio
async def test_s3_get_maps_provider_failure_to_storage_error(s3_client):
    client, _ = s3_client
    client.get_object.side_effect = ClientError(
        {"Error": {"Code": "NoSuchBucket", "Message": "bucket unavailable"}},
        "GetObject",
    )

    with pytest.raises(StorageError, match="NoSuchBucket"):
        await S3Storage().get("private/document.pdf")


@pytest.mark.asyncio
async def test_s3_storage_rejects_keys_outside_private_prefix(s3_client):
    client, _ = s3_client

    with pytest.raises(StorageError, match="Invalid private storage key"):
        await S3Storage().get("../public/document.pdf")

    client.get_object.assert_not_called()


def test_s3_storage_requires_a_valid_endpoint(monkeypatch):
    monkeypatch.setattr(settings, "s3_endpoint_url", "")
    monkeypatch.setattr(settings, "s3_region", "eu-central-003")
    monkeypatch.setattr(settings, "s3_bucket", "bharatvoice-private")
    monkeypatch.setattr(settings, "s3_access_key_id", "test-access-key")
    monkeypatch.setattr(settings, "s3_secret_access_key", "test-secret-key")

    with pytest.raises(StorageError, match="S3_ENDPOINT_URL"):
        S3Storage()
