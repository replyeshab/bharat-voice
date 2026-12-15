from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.services import local_visual_understanding


def test_visual_crop_uses_normalized_bounding_box():
    image = Image.new("RGB", (1000, 800), "white")
    crop = local_visual_understanding._crop_region(image, [0.1, 0.2, 0.5, 0.6])
    assert crop is not None
    assert crop.size == (400, 320)


def test_visual_crop_rejects_invalid_or_tiny_regions():
    image = Image.new("RGB", (100, 100), "white")
    assert local_visual_understanding._crop_region(image, [0.2, 0.2, 0.2, 0.4]) is None
    assert local_visual_understanding._crop_region(image, [0, 0, 1]) is None


@pytest.mark.asyncio
async def test_worker_requires_private_b2_visual_model_manifest(monkeypatch):
    from app.services import model_artifacts

    monkeypatch.setattr(
        local_visual_understanding,
        "settings",
        SimpleNamespace(local_vision_enabled=True, local_vision_model_path=None),
    )
    monkeypatch.setattr(model_artifacts, "is_model_artifact_configured", lambda name: False)

    async def unexpected_download(name):
        raise AssertionError("No model download should occur without a manifest entry.")

    monkeypatch.setattr(model_artifacts, "prepare_model_artifact", unexpected_download)
    with pytest.raises(local_visual_understanding.LocalVisionError, match="required local Qwen vision model is unavailable"):
        await local_visual_understanding.prepare_local_vision_model_path()


@pytest.mark.asyncio
async def test_core_visual_model_cannot_be_disabled(monkeypatch):
    monkeypatch.setattr(
        local_visual_understanding,
        "settings",
        SimpleNamespace(local_vision_enabled=False, local_vision_model_path=None),
    )
    with pytest.raises(local_visual_understanding.LocalVisionError, match="must remain true"):
        await local_visual_understanding.prepare_local_vision_model_path()



@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        ("true", True),
        ("TRUE", True),
        ("false", False),
        ("no", False),
        (1, False),
        (None, False),
    ],
)
def test_handwriting_candidate_requires_explicit_positive_detection(value, expected):
    assert local_visual_understanding._is_explicit_true(value) is expected


def test_vision_adapter_returns_no_candidates_when_no_model_is_configured():
    image = Image.new("RGB", (100, 100), "white")
    regions = [{
        "page": 1,
        "region_id": "p1-image-1",
        "bbox_norm": [0.1, 0.1, 0.9, 0.9],
        "status": "needs_visual_review",
    }]
    assert local_visual_understanding.describe_visual_regions_sync(
        image, regions, None
    ) == []
