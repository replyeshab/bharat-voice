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


def test_core_manifest_requires_all_four_backbone_archives():
    config = SimpleNamespace(local_model_artifacts_json=json.dumps({
        "document_parser": {"key": "private/models/parser.tar.gz", "sha256": "a" * 64},
        "local_vision": {"key": "private/models/vision.tar.gz", "sha256": "b" * 64},
        "local_llm": {"key": "private/models/tutor.tar.gz", "sha256": "c" * 64},
    }))
    issues = model_artifacts.core_model_manifest_issues(config)
    assert any("indictrans2" in issue for issue in issues)
    assert model_artifacts.CORE_MODEL_ARTIFACTS == (
        "document_parser",
        "local_vision",
        "local_llm",
        "indictrans2",
    )


def test_core_model_bundle_validates_paddleocr_and_indictrans2_layouts(tmp_path):
    for name in ("layout", "vl_rec", "en-indic", "indic-en", "indic-indic"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "config.json").write_text("{}", encoding="utf-8")
    model_artifacts.validate_core_model_bundle("document_parser", tmp_path)
    model_artifacts.validate_core_model_bundle("indictrans2", tmp_path)


def test_core_model_bundle_requires_one_gguf_and_vision_weights(tmp_path):
    vision = tmp_path / "vision"
    vision.mkdir()
    (vision / "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf").write_bytes(b"vision model")
    (vision / "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf").write_bytes(b"vision projector")
    model_artifacts.validate_core_model_bundle("local_vision", vision)

    invalid_vision = tmp_path / "invalid-vision"
    invalid_vision.mkdir()
    (invalid_vision / "model.gguf").write_bytes(b"model without projector")
    with pytest.raises(model_artifacts.ModelArtifactError, match="exactly one model GGUF"):
        model_artifacts.validate_core_model_bundle("local_vision", invalid_vision)

    tutor = tmp_path / "tutor"
    tutor.mkdir()
    (tutor / "model.gguf").write_bytes(b"weights")
    model_artifacts.validate_core_model_bundle("local_llm", tutor)
    (tutor / "other.gguf").write_bytes(b"weights")
    with pytest.raises(model_artifacts.ModelArtifactError, match="exactly one GGUF"):
        model_artifacts.validate_core_model_bundle("local_llm", tutor)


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
