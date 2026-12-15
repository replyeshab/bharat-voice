"""Evidence assembly helpers for source-grounded mathematical explanations."""
from __future__ import annotations

import re
from typing import Any, Sequence


def build_concept_evidence(
    concept_chunks: Sequence[tuple[int | None, str]],
    formula_candidates: Sequence[dict[str, Any]],
    source_text: str,
    *,
    max_formula_candidates: int = 12,
) -> list[dict[str, Any]]:
    """Build cited concept evidence and append only source-verifiable formula OCR.

    Secondary vision/LaTeX candidates are intentionally excluded: they are
    review suggestions, not source truth. The Paddle OCR formula string must
    occur in the primary OCR transcript (whitespace-normalized) before it can
    be sent to the explanation model as evidence.
    """
    evidence = [
        {
            "reference_id": index,
            "page_number": page_number,
            "text": text,
            "evidence_kind": "ocr_text",
        }
        for index, (page_number, text) in enumerate(concept_chunks, 1)
    ]
    normalized_source = re.sub(r"\s+", " ", source_text).casefold()
    seen: set[str] = set()

    for formula in formula_candidates[: max(0, max_formula_candidates)]:
        formula_text = str(formula.get("paddle_ocr_formula_text") or "").strip()
        normalized_formula = re.sub(r"\s+", " ", formula_text).casefold()
        if (
            not normalized_formula
            or len(normalized_formula.replace(" ", "")) < 3
            or normalized_formula in seen
            or normalized_formula not in normalized_source
        ):
            continue
        seen.add(normalized_formula)
        evidence.append({
            "reference_id": len(evidence) + 1,
            "page_number": formula.get("page"),
            "text": formula_text,
            "evidence_kind": "verbatim_formula_ocr",
        })
    return evidence
