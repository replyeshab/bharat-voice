from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import model_artifacts


def _archive(entries: list[tuple[str, bytes, str]]) -> Path:
    """Create a small temporary tar.gz with file, directory or symlink entries."""
    import tempfile

    handle = tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False)
    handle.close()
    path = Path(handle.name)
    with tarfile.open(path, "w:gz") as tar:
        for name, payload, kind in entries:
            item = tarfile.TarInfo(name)
            if kind == "file":
                item.size = len(payload)
                tar.addfile(item, io.BytesIO(payload))
            elif kind == "dir":
                item.type = tarfile.DIRTYPE
                tar.addfile(item)
            elif kind == "symlink":
                item.type = tarfile.SYMTYPE
                item.linkname = payload.decode("utf-8")
                tar.addfile(item)
    return path


def test_model_manifest_requires_private_b2_key_and_checksum(monkeypatch):
    monkeypatch.setattr(
        model_artifacts,
        "settings",
        SimpleNamespace(
            local_model_artifacts_json=json.dumps({
                "indictrans2": {
                    "key": "private/models/indictrans2.tar.gz",
                    "sha256": "a" * 64,
                    "max_bytes": 1024,
                    "max_unpacked_bytes": 2048,
                }
            })
        ),
    )
    entry = model_artifacts._manifest_entry("indictrans2")
    assert entry["key"].startswith("private/")
    assert entry["max_unpacked_bytes"] == 2048

    monkeypatch.setattr(
        model_artifacts.settings,
        "local_model_artifacts_json",
        json.dumps({
            "indictrans2": {
                "key": "public/models/indictrans2.tar.gz",
                "sha256": "a" * 64,
            }
        }),
    )
    with pytest.raises(model_artifacts.ModelArtifactError, match="private/"):
        model_artifacts._manifest_entry("indictrans2")


def test_model_manifest_rejects_invalid_hash(monkeypatch):
    monkeypatch.setattr(
        model_artifacts,
        "settings",
        SimpleNamespace(
            local_model_artifacts_json=json.dumps({
                "local_llm": {"key": "private/models/model.tar.gz", "sha256": "not-a-hash"}
            })
        ),
    )
    with pytest.raises(model_artifacts.ModelArtifactError, match="SHA-256"):
        model_artifacts._manifest_entry("local_llm")


def test_safe_model_archive_extracts_regular_files(tmp_path):
    archive = _archive([
        ("weights", b"", "dir"),
        ("weights/config.json", b'{"model_type":"test"}', "file"),
    ])
    destination = tmp_path / "extract"
    destination.mkdir()
    try:
        model_artifacts._safe_extract(
            archive,
            destination,
            max_unpacked_bytes=1024,
        )
        assert (destination / "weights" / "config.json").read_text() == '{"model_type":"test"}'
    finally:
        archive.unlink(missing_ok=True)


def test_safe_model_archive_rejects_path_traversal(tmp_path):
    archive = _archive([("../outside.txt", b"bad", "file")])
    destination = tmp_path / "extract"
    destination.mkdir()
    try:
        with pytest.raises(model_artifacts.ModelArtifactError, match="unsafe path"):
            model_artifacts._safe_extract(
                archive,
                destination,
                max_unpacked_bytes=1024,
            )
        assert not (tmp_path / "outside.txt").exists()
    finally:
        archive.unlink(missing_ok=True)


def test_safe_model_archive_rejects_links_and_expansion_over_limit(tmp_path):
    link_archive = _archive([("weights/link", b"../../outside", "symlink")])
    destination = tmp_path / "extract-link"
    destination.mkdir()
    try:
        with pytest.raises(model_artifacts.ModelArtifactError, match="link or special"):
            model_artifacts._safe_extract(
                link_archive,
                destination,
                max_unpacked_bytes=1024,
            )
    finally:
        link_archive.unlink(missing_ok=True)

    large_archive = _archive([("weights.bin", b"x" * 64, "file")])
    destination = tmp_path / "extract-large"
    destination.mkdir()
    try:
        with pytest.raises(model_artifacts.ModelArtifactError, match="expands beyond"):
            model_artifacts._safe_extract(
                large_archive,
                destination,
                max_unpacked_bytes=16,
            )
    finally:
        large_archive.unlink(missing_ok=True)
