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
async def test_same_language_translation_returns_original_without_loading_model(monkeypatch):
    monkeypatch.setattr(local_translation.settings, "indictrans2_model_root", None)

    result = await local_translation.translate_text("বাংলা লেখা", "bn", "bn")

    assert result == "বাংলা লেখা"

def test_translation_rejects_incomplete_model_batches(monkeypatch):
    from contextlib import nullcontext

    class FakeTokenizer:
        def __call__(self, *args, **kwargs):
            from types import SimpleNamespace
            return {"input_ids": SimpleNamespace(shape=(1, 1))}

        def batch_decode(self, generated, **kwargs):
            return ["translated"]

    class FakeModel:
        def generate(self, **kwargs):
            return object()

    class FakeProcessor:
        def preprocess_batch(self, texts, **kwargs):
            return texts

        def postprocess_batch(self, decoded, **kwargs):
            return []

    class FakeTorch:
        @staticmethod
        def inference_mode():
            return nullcontext()

    monkeypatch.setattr(
        local_translation,
        "_load_model",
        lambda *args, **kwargs: (
            FakeTokenizer(), FakeModel(), FakeProcessor(), FakeTorch()
        ),
    )

    with pytest.raises(local_translation.LocalTranslationError, match="incomplete batch"):
        local_translation.translate_text_sync(
            "The city council approved the new transport plan.",
            "en",
            "bn",
        )
