from pathlib import Path

import pytest

from app import worker


@pytest.mark.asyncio
async def test_worker_backbone_does_not_stage_optional_indictrans2(monkeypatch, tmp_path):
    for name in ("parser", "vision"):
        (tmp_path / name).mkdir()
    tutor = tmp_path / "tutor.gguf"
    tutor.write_bytes(b"model")

    async def fake_prepare_core():
        return {"document_parser": tmp_path / "parser", "local_vision": tmp_path / "vision"}

    async def fake_prepare_parser():
        return tmp_path / "parser"

    async def fake_prepare_vision():
        return tmp_path / "vision"

    async def fake_prepare_tutor():
        return tutor

    monkeypatch.setattr(worker.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(worker, "validate_local_vision_resources", lambda: None)
    monkeypatch.setattr(worker, "prepare_core_model_artifacts", fake_prepare_core)
    monkeypatch.setattr(worker, "prepare_document_parser_root", fake_prepare_parser)
    monkeypatch.setattr(worker, "prepare_local_vision_model_path", fake_prepare_vision)
    monkeypatch.setattr(worker, "prepare_local_learning_bundle", fake_prepare_tutor)
    monkeypatch.setattr(worker, "is_model_artifact_configured", lambda _name: False)

    await worker.prepare_document_intelligence_backbone({})

