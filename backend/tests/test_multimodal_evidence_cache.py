import json
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import multimodal_evidence as visual_evidence


@pytest.mark.asyncio
async def test_document_visual_observations_reuses_cached_verified_shape(monkeypatch):
    cached = [{
        "page": 2,
        "region_id": "p2-diagram",
        "detected_kind": "figure",
        "status": "model_interpretation_unverified",
        "observation": {"structural_description": "A data-flow diagram."},
    }]
    document = SimpleNamespace(
        ocr_structured=json.dumps({
            "pages": [{"page_num": 2, "blocks": []}],
            visual_evidence.VISUAL_CACHE_KEY: {
                "version": visual_evidence.VISUAL_CACHE_VERSION,
                "observations": cached,
            },
        }),
        content_type="application/pdf",
        storage_key="should-not-be-read",
        original_filename="lecture.pdf",
        source_language="en",
    )

    async def should_not_read(*args, **kwargs):
        raise AssertionError("Cached visual observations should not trigger another provider request.")

    monkeypatch.setattr(visual_evidence, "get_storage", lambda: SimpleNamespace(get=should_not_read))
    observed = await visual_evidence.get_document_visual_observations(document)

    assert observed == cached


@pytest.mark.asyncio
async def test_visual_fallback_is_disabled_without_provider_configuration(monkeypatch):
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    document = SimpleNamespace(
        ocr_structured=json.dumps({"pages": []}),
        content_type="application/pdf",
        storage_key="unused",
        original_filename="scan.pdf",
        source_language="en",
    )

    observed = await visual_evidence.get_document_visual_observations(document)

    assert observed == []


def test_visual_evidence_is_grouped_by_page_and_always_qualified():
    notes = [{
        "page": 3,
        "detected_kind": "handwriting",
        "context": "Lecture derivation",
        "status": "model_interpretation_unverified",
        "observation": {
            "transcription": "dy/dx = 2x",
            "uncertainties": ["The superscript is faint."],
        },
    }, {
        "page": 3,
        "detected_kind": "figure",
        "status": "model_interpretation_unverified",
        "observation": {"structural_description": "A two-stage block diagram."},
    }]

    evidence = visual_evidence.visual_observations_to_evidence(notes)

    assert set(evidence) == {3}
    assert evidence[3].count("VISUAL MODEL INTERPRETATION — UNVERIFIED") == 2
    assert "dy/dx = 2x" in evidence[3]
    assert "superscript is faint" in evidence[3]
    assert "two-stage block diagram" in evidence[3]
