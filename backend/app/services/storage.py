import asyncio
from pathlib import Path
from uuid import uuid4
import boto3
from botocore.config import Config
from app.core.config import settings

class StorageError(RuntimeError):
    pass

class LocalStorage:
    def __init__(self):
        self.root = Path(settings.local_storage_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
    async def put(self, content: bytes, suffix: str) -> str:
        key = f"{uuid4().hex}{suffix.lower()}"
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise StorageError("Invalid storage key")
        await asyncio.to_thread(path.write_bytes, content)
        return key
    async def get(self, key: str) -> bytes:
        path = (self.root / key).resolve()
        if self.root not in path.parents or not path.is_file():
            raise StorageError("File not found")
        return await asyncio.to_thread(path.read_bytes)
    async def delete(self, key: str) -> None:
        path = (self.root / key).resolve()
        if self.root in path.parents and path.is_file():
            await asyncio.to_thread(path.unlink)

class S3Storage:
    def __init__(self):
        if not settings.s3_access_key_id or not settings.s3_secret_access_key:
            raise StorageError("S3 credentials are not configured")
        self.client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, region_name=settings.s3_region, aws_access_key_id=settings.s3_access_key_id, aws_secret_access_key=settings.s3_secret_access_key, config=Config(s3={"addressing_style": "path" if settings.s3_use_path_style else "virtual"}))
    async def put(self, content: bytes, suffix: str) -> str:
        key = f"private/{uuid4().hex}{suffix.lower()}"
        await asyncio.to_thread(self.client.put_object, Bucket=settings.s3_bucket, Key=key, Body=content, ServerSideEncryption="AES256")
        return key
    async def get(self, key: str) -> bytes:
        if not key.startswith("private/"):
            raise StorageError("Invalid storage key")
        response = await asyncio.to_thread(self.client.get_object, Bucket=settings.s3_bucket, Key=key)
        return await asyncio.to_thread(response["Body"].read)
    async def delete(self, key: str) -> None:
        if key.startswith("private/"):
            await asyncio.to_thread(self.client.delete_object, Bucket=settings.s3_bucket, Key=key)

_storage = None
def get_storage():
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.storage_backend == "s3" else LocalStorage()
    return _storage
