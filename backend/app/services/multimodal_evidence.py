"""Cached multimodal evidence helpers for document learning.

Visual-model output is always stored as an unverified observation, never as replacement OCR.
"""
from __future__ import annotations

import json
from typing import Any

from app.core.config import settings
from app.services.sarvam_document_ai import SarvamDocumentAIClient
from app.services.storage import get_storage
from app.services.visual_understanding import analyze_document_visual_regions

VISUAL_CACHE_KEY = "bharatvoice_visual_analysis"
VISUAL_CACHE_VERSION = 1
SUPPORTED_VISUAL_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/bmp",
    "image/gif",
    "image/tiff",
}


def _compact_observation(item: dict[str, Any]) -> dict[str, Any]:
    """Keep only bounded, useful provenance; never persist image bytes."""
    observation = item.get("observation")
    if not isinstance(observation, dict):
        observation = {}
    return {
        "page": item.get("page"),
        "region_id": str(item.get("region_id") or "")[:120],
        "detected_kind": str(item.get("detected_kind") or "visual")[:40],
        "detection_source": str(item.get("detection_source") or "")[:120],
        "ocr_text": str(item.get("ocr_text") or "")[:1800],
        "context": str(item.get("context") or "")[:1800],
        "ocr_confidence": item.get("ocr_confidence"),
        "pix2text_latex_candidate": str(item.get("pix2text_latex_candidate") or "")[:1200] or None,
        "pix2text_status": str(item.get("pix2text_status") or "not_available")[:48],
        "status": str(item.get("status") or "unknown")[:48],
        "needs_human_review": True,
        "observation": {
            key: value
            for key, value in observation.items()
            if key in {
                "kind", "transcription", "latex_candidate", "structural_description",
                "labels", "relationships", "uncertainties", "needs_human_review",
            }
        },
    }


async def get_document_visual_observations(document: Any) -> list[dict[str, Any]]:
    """Return cached visual evidence or perform one bounded on-demand analysis.

    The original OCR text remains untouched. For providers that only return plain
    text, Sarvam Document AI is used as a supplementary layout pass when configured.
    """
    try:
        structure = json.loads(document.ocr_structured) if document.ocr_structured else {}
    except (TypeError, json.JSONDecodeError):
        structure = {}
    if not isinstance(structure, dict):
        structure = {}

    cached = structure.get(VISUAL_CACHE_KEY)
    if (
        isinstance(cached, dict)
        and cached.get("version") == VISUAL_CACHE_VERSION
        and isinstance(cached.get("observations"), list)
    ):
        return [item for item in cached["observations"] if isinstance(item, dict)]

    if not isinstance(structure.get("pages"), list) or not structure["pages"]:
        if document.content_type not in SUPPORTED_VISUAL_TYPES or not settings.sarvam_ready:
            return []
        original_file = await get_storage().get(document.storage_key)
        parsed = await SarvamDocumentAIClient().parse_document(
            original_file,
            document.original_filename,
            document.content_type,
            document.source_language,
        )
        candidate_structure = parsed.get("structure")
        if not isinstance(candidate_structure, dict) or not isinstance(candidate_structure.get("pages"), list):
            return []
        structure = candidate_structure
    else:
        original_file = await get_storage().get(document.storage_key)

    visual_regions = await analyze_document_visual_regions(
        original_file,
        document.content_type,
        structure,
    )
    observations = [
        _compact_observation(item)
        for item in visual_regions
        if isinstance(item, dict)
        and item.get("status") in {"model_interpretation_unverified", "visual_analysis_failed"}
    ]
    structure[VISUAL_CACHE_KEY] = {
        "version": VISUAL_CACHE_VERSION,
        "observations": observations[:12],
    }
    document.ocr_structured = json.dumps(structure, ensure_ascii=False)
    return observations


def visual_observations_to_evidence(observations: list[dict[str, Any]]) -> dict[int, str]:
    """Convert cached observations into explicitly qualified, page-addressable retrieval text."""
    by_page: dict[int, list[str]] = {}
    for item in observations:
        try:
            page = int(item.get("page"))
        except (TypeError, ValueError):
            continue
        if page < 1:
            continue
        observation = item.get("observation")
        if not isinstance(observation, dict):
            observation = {}
        kind = str(item.get("detected_kind") or "visual")
        parts = [
            "[VISUAL MODEL INTERPRETATION — UNVERIFIED; check the original page image]",
            f"Region type: {kind}",
        ]
        transcription = observation.get("transcription")
        latex = observation.get("latex_candidate")
        description = observation.get("structural_description")
        if isinstance(transcription, str) and transcription.strip():
            parts.append(f"Candidate transcription (not ground truth): {transcription.strip()[:1200]}")
        if isinstance(latex, str) and latex.strip():
            parts.append(f"Candidate LaTeX (not verified): {latex.strip()[:1200]}")
        if isinstance(description, str) and description.strip():
            parts.append(f"Visual description: {description.strip()[:1800]}")
        for label in ("labels", "relationships", "uncertainties"):
            value = observation.get(label)
            if value:
                rendered = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                parts.append(f"{label.title()}: {rendered[:1600]}")
        context = item.get("context")
        if isinstance(context, str) and context.strip():
            parts.append(f"Nearby OCR context: {context.strip()[:1200]}")
        by_page.setdefault(page, []).append("\n".join(parts))
    return {page: "\n\n".join(items) for page, items in by_page.items()}
