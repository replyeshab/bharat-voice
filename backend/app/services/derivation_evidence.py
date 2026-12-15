"""Evidence assembly helpers for source-grounded mathematical explanations."""
from __future__ import annotations

import re
from typing import Any, Sequence

_PAGE_MARKER = re.compile(
    r"(?im)^\s*(?:---\s*Page\s+(\d+)\s*---|\[Page\s+(\d+)\])\s*$"
)
_MATH_TOKEN_BOUNDARY = r"[\w^_=<>+\-*/×÷≤≥≠≈·⋅.]"


def _normalise_source_whitespace(value: str) -> str:
    """Collapse whitespace only; mathematical case and symbols are significant."""
    return re.sub(r"\s+", " ", value or "").strip()


def _split_source_pages(source_text: str) -> dict[int, str]:
    """Return source text indexed by explicit page markers; never guess page mapping."""
    pages: dict[int, list[str]] = {}
    current_page: int | None = None

    for line in (source_text or "").splitlines():
        marker = _PAGE_MARKER.match(line)
        if marker:
            raw_page = marker.group(1) or marker.group(2)
            current_page = int(raw_page)
            pages.setdefault(current_page, [])
            continue
        if current_page is not None and line.strip():
            pages[current_page].append(line.strip())

    return {
        page: _normalise_source_whitespace("\n".join(lines))
        for page, lines in pages.items()
    }


def _formula_occurs_as_complete_expression(page_source: str, formula: str) -> bool:
    """Reject substring matches inside longer variable names or expressions."""
    pattern = (
        rf"(?<!{_MATH_TOKEN_BOUNDARY})"
        rf"{re.escape(formula)}"
        rf"(?!{_MATH_TOKEN_BOUNDARY})"
    )
    return re.search(pattern, page_source) is not None


def build_concept_evidence(
    concept_chunks: Sequence[tuple[int | None, str]],
    formula_candidates: Sequence[dict[str, Any]],
    source_text: str,
    *,
    max_formula_candidates: int = 12,
) -> list[dict[str, Any]]:
    """Build cited concept evidence and append only page-matched formula OCR.

    Secondary vision/LaTeX candidates are intentionally excluded: they are
    review suggestions, not source truth. The Paddle OCR formula string must
    occur as a complete expression on the same explicitly marked source page
    before it is sent to the explanation model as evidence. Matching is
    whitespace-insensitive only: mathematical case and symbols are preserved.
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
    source_pages = _split_source_pages(source_text)
    seen: set[tuple[int, str]] = set()

    for formula in formula_candidates[: max(0, max_formula_candidates)]:
        formula_text = str(formula.get("paddle_ocr_formula_text") or "").strip()
        normalized_formula = _normalise_source_whitespace(formula_text)
        raw_page = formula.get("page")
        try:
            page_number = int(raw_page)
        except (TypeError, ValueError):
            continue

        page_source = source_pages.get(page_number)
        if (
            not normalized_formula
            or len(normalized_formula.replace(" ", "")) < 3
            or not page_source
            or not _formula_occurs_as_complete_expression(page_source, normalized_formula)
        ):
            continue

        dedupe_key = (page_number, normalized_formula)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        evidence.append({
            "reference_id": len(evidence) + 1,
            "page_number": page_number,
            "text": formula_text,
            "evidence_kind": "verbatim_formula_ocr",
        })
    return evidence


def _sample_indices(indices: Sequence[int], limit: int) -> list[int]:
    """Select deterministic, evenly distributed indices without duplicates."""
    if limit <= 0 or not indices:
        return []
    if len(indices) <= limit:
        return list(indices)
    if limit == 1:
        return [indices[len(indices) // 2]]
    positions = [
        round(position * (len(indices) - 1) / (limit - 1))
        for position in range(limit)
    ]
    return list(dict.fromkeys(indices[position] for position in positions))


def prioritize_concept_chunks(
    concept_chunks: Sequence[tuple[int | None, str]],
    formula_candidates: Sequence[dict[str, Any]],
    source_text: str,
    *,
    max_chunks: int = 8,
) -> list[tuple[int | None, str]]:
    """Keep formula-page context in the tutor window without losing global coverage.

    Exact Paddle formula OCR chunks are prioritized only when the expression
    matches the explicitly marked source page. Other chunks from those pages
    follow, then evenly sampled chunks from the rest of the document. Secondary
    vision/LaTeX candidates and fallback page numbers are never used for selection.
    """
    if max_chunks <= 0 or not concept_chunks:
        return []
    if len(concept_chunks) <= max_chunks:
        return list(concept_chunks)

    source_pages = _split_source_pages(source_text)
    formula_pages: set[int] = set()
    formula_texts: dict[int, list[str]] = {}
    for formula in formula_candidates:
        try:
            page_number = int(formula.get("page"))
        except (TypeError, ValueError):
            continue
        formula_text = _normalise_source_whitespace(
            str(formula.get("paddle_ocr_formula_text") or "")
        )
        page_source = source_pages.get(page_number)
        if (
            len(formula_text.replace(" ", "")) < 3
            or not page_source
            or not _formula_occurs_as_complete_expression(page_source, formula_text)
        ):
            continue
        formula_pages.add(page_number)
        formula_texts.setdefault(page_number, []).append(formula_text)

    exact_formula_indices: list[int] = []
    formula_page_context_indices: list[int] = []
    remaining_indices: list[int] = []
    for index, (page_number, chunk) in enumerate(concept_chunks):
        normalized_chunk = _normalise_source_whitespace(chunk)
        if page_number in formula_pages:
            if any(
                _formula_occurs_as_complete_expression(normalized_chunk, formula_text)
                for formula_text in formula_texts.get(int(page_number), [])
            ):
                exact_formula_indices.append(index)
            else:
                formula_page_context_indices.append(index)
        else:
            remaining_indices.append(index)

    # Reserve room for nearby explanatory context and document-wide coverage.
    formula_slots = min(len(exact_formula_indices), max(1, max_chunks // 2))
    selected = _sample_indices(exact_formula_indices, formula_slots)
    remaining_slots = max_chunks - len(selected)

    page_context = _sample_indices(
        formula_page_context_indices,
        min(len(formula_page_context_indices), remaining_slots),
    )
    selected.extend(page_context)
    remaining_slots = max_chunks - len(selected)

    selected.extend(_sample_indices(remaining_indices, remaining_slots))
    if len(selected) < max_chunks:
        used = set(selected)
        fallback = [
            index for index in range(len(concept_chunks))
            if index not in used
        ]
        selected.extend(_sample_indices(fallback, max_chunks - len(selected)))

    return [concept_chunks[index] for index in sorted(set(selected))[:max_chunks]]
