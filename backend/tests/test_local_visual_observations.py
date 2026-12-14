import json
from types import SimpleNamespace

import pytest

from app.services.local_ocr import get_local_visual_observations


@pytest.mark.asyncio
async def test_new_parser_figure_and_handwriting_candidates_reach_learning_workspace():
    document = SimpleNamespace(
        ocr_structured=json.dumps({
            "review_regions": [{
                "page": 1,
                "region_id": "p1-text-1",
                "detected_kind": "low_confidence_text",
                "task_kind": "handwriting_ocr",
                "candidate_transcription": "The handwritten derivative is dy/dx.",
                "candidate_language_guess": "en",
                "status": "model_interpretation_unverified",
            }],
            "visual_regions": [{
                "page": 1,
                "region_id": "p1-figure-1",
                "detected_kind": "figure",
                "candidate_description": "A flowchart with three connected stages.",
                "candidate_visible_text": ["Input", "Process", "Output"],
                "candidate_relationships": ["Input points to Process", "Process points to Output"],
                "status": "model_interpretation_unverified",
            }],
        })
    )

    observations = await get_local_visual_observations(document)

    assert len(observations) == 2
    handwriting = next(item for item in observations if item["region_id"] == "p1-text-1")
    figure = next(item for item in observations if item["region_id"] == "p1-figure-1")
    assert handwriting["observation"]["kind"] == "handwriting"
    assert handwriting["observation"]["transcription"] == "The handwritten derivative is dy/dx."
    assert figure["observation"]["kind"] == "embedded_image_or_diagram"
    assert figure["observation"]["structural_description"] == "A flowchart with three connected stages."
