"""Safe, checksum-verified model artifact staging from private Backblaze B2.

Only explicitly configured private/ object keys are downloaded. Archives are streamed
to disk, SHA-256 checked, and extracted without links or path traversal.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import tarfile
import threading
from pathlib import Path, PurePosixPath
from typing import Any

from app.core.config import settings
from app.services.storage import StorageError, get_storage

_ALLOWED_ARTIFACTS = {"indictrans2", "pix2text", "paddleocr", "handwriting", "local_llm", "local_vision"}
_ARTIFACT_LOCKS: dict[str, threading.Lock] = {}
_LOCK_GUARD = threading.Lock()


class ModelArtifactError(RuntimeError):
    """Raised when an optional local model artifact cannot be staged safely."""


def _artifact_lock(name: str) -> threading.Lock:
    with _LOCK_GUARD:
        return _ARTIFACT_LOCKS.setdefault(name, threading.Lock())


def _manifest_entry(name: str) -> dict[str, Any]:
    raw = (settings.local_model_artifacts_json or "").strip()
    if not raw:
        raise ModelArtifactError(
            "No local model artifacts are configured. Set LOCAL_MODEL_ARTIFACTS_JSON "
            "with a private B2 object key and its SHA-256 checksum."
        )
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ModelArtifactError("LOCAL_MODEL_ARTIFACTS_JSON is not valid JSON.") from exc
    if not isinstance(manifest, dict):
        raise ModelArtifactError("The local model artifact manifest must be a JSON object.")
    entry = manifest.get(name)
    if not isinstance(entry, dict):
        raise ModelArtifactError(f"No '{name}' model artifact is configured.")
    key = entry.get("key")
    digest = entry.get("sha256")
    if not isinstance(key, str) or not key.startswith("private/"):
        raise ModelArtifactError("Model artifacts must use a private/ B2 object key.")
    key_parts = key.split("/")
    if any(part in {"", ".", ".."} for part in key_parts):
        raise ModelArtifactError("The configured model artifact key is invalid.")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ModelArtifactError("Every model artifact must include a 64-character SHA-256.")
    try:
        int(digest, 16)
    except ValueError as exc:
        raise ModelArtifactError("The configured model SHA-256 is not hexadecimal.") from exc
    max_bytes = entry.get("max_bytes", 4_000_000_000)
    if not isinstance(max_bytes, int) or max_bytes < 1 or max_bytes > 8_000_000_000:
        raise ModelArtifactError("Model artifact max_bytes must be between 1 and 8 GB.")
    max_unpacked_bytes = entry.get("max_unpacked_bytes", 8_000_000_000)
    if (
        not isinstance(max_unpacked_bytes, int)
        or max_unpacked_bytes < 1
        or max_unpacked_bytes > 16_000_000_000
    ):
        raise ModelArtifactError(
            "Model artifact max_unpacked_bytes must be between 1 and 16 GB."
        )
    return {
        "key": key,
        "sha256": digest.lower(),
        "max_bytes": max_bytes,
        "max_unpacked_bytes": max_unpacked_bytes,
    }



def is_model_artifact_configured(name: str) -> bool:
    """Return whether a named optional model has a valid private-B2 manifest entry."""
    try:
        _manifest_entry(name)
        return True
    except ModelArtifactError:
        return False


def _safe_extract(
    archive_path: Path,
    destination: Path,
    *,
    max_unpacked_bytes: int,
    max_members: int = 100_000,
) -> None:
    root = destination.resolve()
    with tarfile.open(archive_path, mode="r:gz") as archive:
        members = archive.getmembers()
        if len(members) > max_members:
            raise ModelArtifactError("The model archive contains too many entries.")
        unpacked_bytes = sum(max(0, int(member.size)) for member in members if member.isfile())
        if unpacked_bytes > max_unpacked_bytes:
            raise ModelArtifactError("The model archive expands beyond its configured size limit.")
        safe_members = []
        for member in members:
            relative = PurePosixPath(member.name)
            parts = tuple(part for part in relative.parts if part not in {"", "."})
            if relative.is_absolute() or any(part == ".." for part in parts):
                raise ModelArtifactError("The model archive contains an unsafe path.")
            if not parts and member.isdir():
                continue
            if not parts:
                raise ModelArtifactError("The model archive contains an unsafe path.")
            if not (member.isdir() or member.isfile()):
                raise ModelArtifactError("The model archive contains a link or special file.")
            # Ignore untrusted archive mode bits. Model files remain readable by
            # the worker, while directories are traversable and non-writable by others.
            member.mode = 0o755 if member.isdir() else 0o644
            target = (root / Path(*parts)).resolve()
            if target != root and root not in target.parents:
                raise ModelArtifactError("The model archive contains a path traversal entry.")
            safe_members.append(member)
        archive.extractall(path=root, members=safe_members)


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _stage_sync(name: str, entry: dict[str, Any]) -> Path:
    cache_root = Path(settings.local_model_cache_dir).expanduser().resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    destination = (cache_root / name).resolve()
    if cache_root not in destination.parents:
        raise ModelArtifactError("Invalid local model cache destination.")
    marker = destination / ".artifact-sha256"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == entry["sha256"]:
        return destination
    raise ModelArtifactError(
        "The configured model archive has not been downloaded yet. "
        "Use prepare_model_artifact() to stage it from private B2 storage."
    )


async def prepare_model_artifact(name: str) -> Path:
    """Download and safely extract a configured model archive once per worker."""
    if name not in _ALLOWED_ARTIFACTS:
        raise ModelArtifactError("Unknown local model artifact name.")
    entry = _manifest_entry(name)
    lock = _artifact_lock(name)
    acquired = await asyncio.to_thread(lock.acquire, True)
    if not acquired:
        raise ModelArtifactError("Could not acquire the model staging lock.")
    try:
        try:
            ready = await asyncio.to_thread(_stage_sync, name, entry)
            return ready
        except ModelArtifactError as exc:
            if "has not been downloaded yet" not in str(exc):
                raise

        cache_root = Path(settings.local_model_cache_dir).expanduser().resolve()
        cache_root.mkdir(parents=True, exist_ok=True)
        archive_path = cache_root / f".{name}.tar.gz"
        staging = cache_root / f".{name}.staging"
        destination = cache_root / name
        storage = get_storage()
        downloader = getattr(storage, "download_to_file", None)
        if downloader is None:
            raise ModelArtifactError(
                "B2 model staging requires STORAGE_BACKEND=s3 and the configured private B2 bucket."
            )
        try:
            await downloader(
                entry["key"],
                archive_path,
                max_bytes=entry["max_bytes"],
            )
            actual_digest = await asyncio.to_thread(_hash_file, archive_path)
            if actual_digest != entry["sha256"]:
                raise ModelArtifactError("The B2 model archive SHA-256 did not match the manifest.")
            await asyncio.to_thread(shutil.rmtree, staging, True)
            staging.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(
                _safe_extract,
                archive_path,
                staging,
                max_unpacked_bytes=entry["max_unpacked_bytes"],
            )
            (staging / ".artifact-sha256").write_text(entry["sha256"], encoding="utf-8")
            await asyncio.to_thread(shutil.rmtree, destination, True)
            await asyncio.to_thread(staging.replace, destination)
            return destination
        except ModelArtifactError:
            await asyncio.to_thread(shutil.rmtree, staging, True)
            raise
        except (StorageError, OSError, tarfile.TarError) as exc:
            await asyncio.to_thread(shutil.rmtree, staging, True)
            raise ModelArtifactError(
                "The model archive could not be staged from private B2 storage."
            ) from exc
        finally:
            await asyncio.to_thread(archive_path.unlink, missing_ok=True)
    finally:
        lock.release()
