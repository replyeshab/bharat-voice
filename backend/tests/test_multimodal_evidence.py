import json

from app.services.multimodal_evidence import (
    _compact_observation,
    visual_observations_to_evidence,
)


def test_visual_evidence_is_page_addressable_and_explicitly_unverified():
    notes = [{
        "page": 4,
        "region_id": "p4-diagram",
        "detected_kind": "figure",
        "status": "model_interpretation_unverified",
        "ocr_text": "Input output",
        "context": "System architecture",
        "observation": {
            "structural_description": "Input connects to a processing block, then to output.",
            "labels": ["Input", "Processing", "Output"],
            "relationships": ["Input flows to Processing", "Processing flows to Output"],
            "uncertainties": ["A small connector label is unreadable."],
            "needs_human_review": True,
        },
    }]

    evidence = visual_observations_to_evidence(notes)

    assert set(evidence) == {4}
    assert "VISUAL MODEL INTERPRETATION — UNVERIFIED" in evidence[4]
    assert "Processing" in evidence[4]
    assert "unreadable" in evidence[4]


def test_visual_cache_bounds_untrusted_model_output_and_keeps_provenance():
    item = {
        "page": 2,
        "region_id": "region-2",
        "detected_kind": "handwriting",
        "detection_source": "low OCR confidence",
        "ocr_text": "x = ?",
        "context": "Derivative notes",
        "ocr_confidence": 0.31,
        "pix2text_latex_candidate": "x^2",
        "status": "model_interpretation_unverified",
        "observation": {
            "transcription": "dy/dx = 2x",
            "latex_candidate": "2x",
            "structural_description": "handwritten derivative",
            "labels": [],
            "relationships": [],
            "uncertainties": ["First symbol uncertain."],
            "needs_human_review": True,
            "unrelated": "must not be persisted",
        },
    }

    compact = _compact_observation(item)

    assert compact["detected_kind"] == "handwriting"
    assert compact["ocr_confidence"] == 0.31
    assert compact["pix2text_latex_candidate"] == "x^2"
    assert "unrelated" not in compact["observation"]
    assert compact["needs_human_review"] is True
