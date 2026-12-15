from pathlib import Path

import pytest

from app import worker


@pytest.mark.asyncio
async def test_worker_backbone_requires_translation_bundle(monkeypatch, tmp_path):
    parser = tmp_path / "parser"
    vision = tmp_path / "vision"
    translation = tmp_path / "translation"
    for directory in (parser, vision, translation):
        directory.mkdir()
    tutor = tmp_path / "tutor.gguf"
    tutor.write_bytes(b"model")
    calls = []

    async def fake_prepare_core():
        return {
            "document_parser": parser,
            "local_vision": vision,
            "local_llm": tmp_path,
            "indictrans2": translation,
        }

    async def fake_prepare_parser():
        return parser

    async def fake_prepare_vision():
        return vision

    async def fake_prepare_translation():
        calls.append("indictrans2")
        return translation

    async def fake_prepare_tutor():
        return tutor

    monkeypatch.setattr(worker.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(worker, "validate_local_vision_resources", lambda: None)
    monkeypatch.setattr(worker, "prepare_core_model_artifacts", fake_prepare_core)
    monkeypatch.setattr(worker, "prepare_document_parser_root", fake_prepare_parser)
    monkeypatch.setattr(worker, "prepare_local_vision_model_path", fake_prepare_vision)
    monkeypatch.setattr(worker, "prepare_translation_bundle", fake_prepare_translation)
    monkeypatch.setattr(worker, "prepare_local_learning_bundle", fake_prepare_tutor)

    await worker.prepare_document_intelligence_backbone({})

    assert calls == ["indictrans2"]


@pytest.mark.asyncio
async def test_worker_startup_fails_when_translation_bundle_is_missing(monkeypatch, tmp_path):
    parser = tmp_path / "parser"
    vision = tmp_path / "vision"
    parser.mkdir()
    vision.mkdir()
    tutor = tmp_path / "tutor.gguf"
    tutor.write_bytes(b"model")

    async def fake_prepare_core():
        return {"document_parser": parser, "local_vision": vision, "local_llm": tmp_path}

    async def fake_prepare_parser():
        return parser

    async def fake_prepare_vision():
        return vision

    async def fake_prepare_translation():
        raise worker.LocalTranslationError("Required IndicTrans2 archive is missing.")

    async def fake_prepare_tutor():
        return tutor

    monkeypatch.setattr(worker.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(worker, "validate_local_vision_resources", lambda: None)
    monkeypatch.setattr(worker, "prepare_core_model_artifacts", fake_prepare_core)
    monkeypatch.setattr(worker, "prepare_document_parser_root", fake_prepare_parser)
    monkeypatch.setattr(worker, "prepare_local_vision_model_path", fake_prepare_vision)
    monkeypatch.setattr(worker, "prepare_translation_bundle", fake_prepare_translation)
    monkeypatch.setattr(worker, "prepare_local_learning_bundle", fake_prepare_tutor)

    with pytest.raises(RuntimeError, match="worker startup blocked"):
        await worker.prepare_document_intelligence_backbone({})
