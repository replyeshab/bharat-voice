import asyncio
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import boto3
import structlog
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

logger = structlog.get_logger(__name__)


class StorageError(RuntimeError):
    """A safe, provider-independent private-storage failure."""


def _provider_storage_error(operation: str, exc: Exception) -> StorageError:
    """Normalize SDK/network failures without leaking credentials or signed URLs."""
    provider_code = None
    if isinstance(exc, ClientError):
        provider_code = str(exc.response.get("Error", {}).get("Code") or "Unknown")
        message = f"the provider rejected the request ({provider_code})"
    else:
        message = "the storage provider could not be reached or returned an I/O error"

    logger.error(
        "private_object_storage_operation_failed",
        operation=operation,
        error_type=type(exc).__name__,
        provider_code=provider_code,
    )
    return StorageError(f"Private object storage {operation} failed: {message}.")


def _validate_private_key(key: str) -> None:
    parts = key.split("/") if isinstance(key, str) else []
    if (
        not key.startswith("private/")
        or len(parts) < 2
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise StorageError("Invalid private storage key")


class LocalStorage:
    def __init__(self):
        self.root = Path(settings.local_storage_path).resolve()
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError("Local private storage is not available.") from exc

    async def put(self, content: bytes, suffix: str) -> str:
        key = f"{uuid4().hex}{suffix.lower()}"
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise StorageError("Invalid storage key")
        try:
            await asyncio.to_thread(path.write_bytes, content)
        except OSError as exc:
            raise StorageError("Local private storage upload failed.") from exc
        return key

    async def get(self, key: str) -> bytes:
        path = (self.root / key).resolve()
        if self.root not in path.parents or not path.is_file():
            raise StorageError("File not found")
        try:
            return await asyncio.to_thread(path.read_bytes)
        except OSError as exc:
            raise StorageError("Local private storage download failed.") from exc

    async def delete(self, key: str) -> None:
        path = (self.root / key).resolve()
        if self.root in path.parents and path.is_file():
            try:
                await asyncio.to_thread(path.unlink)
            except OSError as exc:
                raise StorageError("Local private storage deletion failed.") from exc


class S3Storage:
    def __init__(self):
        endpoint_url = (settings.s3_endpoint_url or "").strip()
        parsed_endpoint = urlsplit(endpoint_url)
        if (
            parsed_endpoint.scheme not in {"http", "https"}
            or not parsed_endpoint.hostname
            or parsed_endpoint.username is not None
            or parsed_endpoint.password is not None
            or parsed_endpoint.query
            or parsed_endpoint.fragment
        ):
            raise StorageError("S3_ENDPOINT_URL must be a valid HTTP(S) endpoint URL.")
        if not settings.s3_bucket or not settings.s3_region.strip():
            raise StorageError("S3_BUCKET and S3_REGION must be configured.")
        if not settings.s3_access_key_id or not settings.s3_secret_access_key:
            raise StorageError("S3 credentials are not configured.")

        try:
            self.client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                region_name=settings.s3_region,
                aws_access_key_id=settings.s3_access_key_id,
                aws_secret_access_key=settings.s3_secret_access_key,
                config=Config(
                    connect_timeout=5,
                    read_timeout=30,
                    retries={"max_attempts": 3, "mode": "standard"},
                    s3={
                        "addressing_style": (
                            "path" if settings.s3_use_path_style else "virtual"
                        )
                    },
                ),
            )
        except BotoCoreError as exc:
            raise _provider_storage_error("client initialization", exc) from exc

    async def put(self, content: bytes, suffix: str) -> str:
        key = f"private/{uuid4().hex}{suffix.lower()}"
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=settings.s3_bucket,
                Key=key,
                Body=content,
                # Backblaze B2 supports AES256 SSE-B2 through its S3-compatible API.
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            raise _provider_storage_error("upload", exc) from exc
        return key

    async def get(self, key: str) -> bytes:
        _validate_private_key(key)
        try:
            response = await asyncio.to_thread(
                self.client.get_object,
                Bucket=settings.s3_bucket,
                Key=key,
            )
            body = response["Body"]
            try:
                return await asyncio.to_thread(body.read)
            finally:
                await asyncio.to_thread(body.close)
        except (BotoCoreError, ClientError, OSError, KeyError) as exc:
            raise _provider_storage_error("download", exc) from exc

    async def download_to_file(
        self,
        key: str,
        destination: str | Path,
        *,
        max_bytes: int,
    ) -> Path:
        """Stream a private B2 object to disk without loading model weights into RAM."""
        _validate_private_key(key)
        target = Path(destination).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".part")

        def _stream_download() -> None:
            response = None
            written = 0
            try:
                metadata = self.client.head_object(Bucket=settings.s3_bucket, Key=key)
                declared_size = int(metadata.get("ContentLength") or 0)
                if declared_size < 1 or declared_size > max_bytes:
                    raise StorageError("Model artifact size is outside the configured safety limit.")
                response = self.client.get_object(Bucket=settings.s3_bucket, Key=key)
                body = response["Body"]
                with temporary.open("wb") as output:
                    while True:
                        chunk = body.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > max_bytes:
                            raise StorageError("Model artifact exceeded the configured safety limit.")
                        output.write(chunk)
                    output.flush()
                if written != declared_size:
                    raise StorageError("Model artifact download was incomplete.")
            finally:
                if response is not None:
                    try:
                        response["Body"].close()
                    except Exception:
                        pass

        try:
            await asyncio.to_thread(_stream_download)
            await asyncio.to_thread(temporary.replace, target)
            return target
        except StorageError:
            try:
                await asyncio.to_thread(temporary.unlink, missing_ok=True)
            except OSError:
                pass
            raise
        except (BotoCoreError, ClientError, OSError, KeyError, ValueError) as exc:
            try:
                await asyncio.to_thread(temporary.unlink, missing_ok=True)
            except OSError:
                pass
            raise _provider_storage_error("model artifact download", exc) from exc

    async def delete(self, key: str) -> None:
        _validate_private_key(key)
        try:
            await asyncio.to_thread(
                self.client.delete_object,
                Bucket=settings.s3_bucket,
                Key=key,
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            raise _provider_storage_error("deletion", exc) from exc


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.storage_backend == "s3" else LocalStorage()
    return _storage
