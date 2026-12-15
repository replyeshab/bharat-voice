from types import SimpleNamespace

import pytest

from app.services import local_translation, model_artifacts


@pytest.mark.asyncio
async def test_translate_text_surfaces_safe_b2_artifact_diagnostic(monkeypatch):
    monkeypatch.setattr(local_translation.settings, "indictrans2_model_root", None)

    async def missing_artifact(name: str):
        assert name == "indictrans2"
        raise model_artifacts.ModelArtifactError(
            "No 'indictrans2' model artifact is configured."
        )

    monkeypatch.setattr(model_artifacts, "prepare_model_artifact", missing_artifact)

    with pytest.raises(local_translation.LocalTranslationError) as error:
        await local_translation.translate_text("Hello world.", "en", "bn")

    assert "LOCAL_MODEL_ARTIFACTS_JSON" in str(error.value)
    assert "No 'indictrans2' model artifact is configured." in str(error.value)


@pytest.mark.asyncio
async def test_translation_same_language_does_not_require_optional_model(monkeypatch):
    monkeypatch.setattr(local_translation.settings, "indictrans2_model_root", None)

    result = await local_translation.translate_text("বাংলা লেখা", "bn", "bn")

    assert result == "বাংলা লেখা"
