"""Free, offline, evidence-preserving study summaries.

This module intentionally does not call a hosted LLM or translation API. It builds
revision notes only from verbatim source sentences, so the summary stage cannot
invent a factual claim. It is an extractive baseline, not a claim of human-level
abstractive summarization.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

SUMMARY_STYLES = {"quick", "detailed", "exam"}
MAX_SUMMARY_INPUT_CHARS = 72_000
PAGE_MARKER = re.compile(
    r"(?im)^\s*(?:---\s*Page\s+(\d+)\s*---|\[Page\s+(\d+)\])\s*$"
)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?।؟])\s+")
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
FORMULA_SIGNAL = re.compile(
    r"(?:=|≤|≥|≠|≈|∑|∫|√|∞|∂|∇|\\frac|\\sqrt|\\sum|\\int|"
    r"\b(?:theorem|lemma|corollary|definition|algorithm|formula|equation|"
    r"matrix|determinant|eigenvalue|derivative|integral)\b)",
    re.IGNORECASE,
)


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFC", value or "").casefold()
    return re.sub(r"\s+", " ", value).strip()


def verify_source_excerpt(source: str, excerpt: str) -> bool:
    """Return True only when an excerpt is a literal contiguous source span."""
    quote = _normalise(excerpt)
    if not quote:
        return False
    return quote in _normalise(source)


def extract_page_numbers(text: str) -> list[int]:
    pages: list[int] = []
    for match in PAGE_MARKER.finditer(text):
        raw = match.group(1) or match.group(2)
        if raw:
            page = int(raw)
            if page not in pages:
                pages.append(page)
    return pages


def _source_sections(source: str) -> list[tuple[int | None, list[str]]]:
    sections: list[tuple[int | None, list[str]]] = []
    page: int | None = None
    lines: list[str] = []
    for line in source.splitlines():
        marker = PAGE_MARKER.match(line)
        if marker:
            if lines:
                sections.append((page, lines))
            page = int(marker.group(1) or marker.group(2))
            lines = []
            continue
        if line.strip():
            lines.append(line.strip())
    if lines:
        sections.append((page, lines))
    return sections or [(None, [source.strip()])]


def _sentences(lines: list[str]) -> list[str]:
    output: list[str] = []
    for line in lines:
        if not line:
            continue
        # Preserve equations, table rows and short headings as indivisible source units.
        if "|" in line or len(line) <= 100 or FORMULA_SIGNAL.search(line):
            output.append(line)
            continue
        pieces = SENTENCE_SPLIT.split(line)
        output.extend(piece.strip() for piece in pieces if piece.strip())
    return output


def _token_score(sentences: list[str]) -> dict[str, float]:
    tokenized = [set(_normalise(token) for token in TOKEN_RE.findall(item)) for item in sentences]
    frequency: Counter[str] = Counter(token for row in tokenized for token in row)
    max_frequency = max(frequency.values(), default=1)
    return {token: count / max_frequency for token, count in frequency.items()}


def _score_sentence(sentence: str, index: int, total: int, weights: dict[str, float]) -> float:
    tokens = [_normalise(token) for token in TOKEN_RE.findall(sentence)]
    if not tokens:
        return 0.0
    lexical = sum(weights.get(token, 0.0) for token in tokens) / max(1, len(tokens))
    length = len(tokens)
    length_bonus = 0.12 if 8 <= length <= 42 else 0.0
    position_bonus = 0.12 if index < max(1, total // 3) else 0.0
    formula_bonus = 0.35 if FORMULA_SIGNAL.search(sentence) else 0.0
    numeric_bonus = 0.12 if re.search(r"\d", sentence) else 0.0
    heading_bonus = 0.10 if sentence.endswith(":") else 0.0
    return lexical + length_bonus + position_bonus + formula_bonus + numeric_bonus + heading_bonus


def _ranked_verbatim_items(lines: list[str], limit: int) -> list[str]:
    items = _sentences(lines)
    if not items:
        return []
    weights = _token_score(items)
    ranked = sorted(
        enumerate(items),
        key=lambda pair: _score_sentence(pair[1], pair[0], len(items), weights),
        reverse=True,
    )
    chosen: list[str] = []
    seen: set[str] = set()
    for _, item in ranked:
        normalized = _normalise(item)
        if not normalized or normalized in seen:
            continue
        if any(normalized in existing or existing in normalized for existing in seen):
            continue
        chosen.append(item)
        seen.add(normalized)
        if len(chosen) >= limit:
            break
    selected = set(chosen)
    return [item for item in items if item in selected]


def _cite(item: str, page: int | None) -> str:
    return f"{item} [Page {page}]" if page is not None else item


def summarize_educational_content(
    text: str,
    *,
    style: str,
    response_language: str = "en",
    client: Any | None = None,
    visual_notes: list[dict[str, Any]] | None = None,
) -> str:
    """Create revision notes from exact source spans; no remote model is used."""
    del client, visual_notes, response_language
    if style not in SUMMARY_STYLES:
        raise ValueError("Choose quick, detailed or exam summary mode.")
    source = (text or "").strip()
    if not source:
        raise ValueError("There is no readable learning material to summarize.")
    if len(source) > MAX_SUMMARY_INPUT_CHARS:
        raise ValueError(
            "This document is too long for one summary. Select a shorter document "
            "or split the material into smaller sections."
        )

    sections = _source_sections(source)
    lines_out = ["# Source-grounded study notes", ""]
    if style == "quick":
        lines_out.extend(["## Quick revision", ""])
        per_page = 4
    elif style == "detailed":
        lines_out.extend(["## Detailed source notes", ""])
        per_page = 10
    else:
        lines_out.extend(["## Exam-oriented revision", ""])
        per_page = 6

    for page, lines in sections:
        candidates = _ranked_verbatim_items(lines, per_page)
        if not candidates:
            continue
        lines_out.extend([f"### Page {page}" if page is not None else "### Source material", ""])
        for item in candidates:
            lines_out.append(f"- {_cite(item, page)}")
        lines_out.append("")

    if style == "exam":
        formula_lines = [
            _cite(line.strip(), page)
            for page, section_lines in sections
            for line in section_lines
            if FORMULA_SIGNAL.search(line) and line.strip()
        ]
        if formula_lines:
            lines_out.extend(["## Formula and technical-expression review", ""])
            lines_out.extend(f"- {item}" for item in dict.fromkeys(formula_lines))
            lines_out.append("")
        lines_out.extend([
            "## Verification checklist",
            "- Recheck every equation, sign, exponent, subscript, unit and matrix entry against the original page.",
            "- Treat unclear handwriting and low-confidence OCR as unresolved, not as a guessed value.",
            "- Use the cited source page to confirm conditions, exceptions and definitions.",
            "",
        ])

    lines_out.extend([
        "> Offline mode: notes are selected from verbatim OCR text. They remain in the document's source language; no paid model or translation API was called.",
        "",
    ])
    result = "\n".join(lines_out).strip()
    for line in result.splitlines():
        if line.startswith("- ") and not line.startswith(("- Recheck", "- Treat", "- Use")):
            quote = re.sub(r" \[Page \d+\]$", "", line[2:])
            if not verify_source_excerpt(source, quote):
                raise RuntimeError("Summary grounding invariant failed; an unsupported excerpt was rejected.")
    return result


def generate_concept_map(
    summary: str,
    *,
    client: Any | None = None,
    allow_page_refs: bool = True,
) -> dict[str, Any] | None:
    """No generated concept graph in offline mode; avoid inventing relationships."""
    del summary, client, allow_page_refs
    return None


def summarize_newspaper_content(
    articles: list[dict[str, Any]],
    *,
    style: str = "quick",
) -> str:
    """Build an extractive newspaper digest from classified article candidates.

    Every bullet is a verbatim source span with its page number. Advertisement
    blocks are never accepted by this function; callers must pass classified
    editorial article candidates only.
    """
    if style not in {"quick", "detailed"}:
        raise ValueError("Choose quick or detailed newspaper digest mode.")
    valid = [
        item for item in articles
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ]
    if not valid:
        raise ValueError("No classified newspaper articles are available to summarize.")

    lines = ["# Newspaper digest", ""]
    if style == "quick":
        lines.extend(["## Main headlines and essential facts", ""])
        per_article = 2
    else:
        lines.extend(["## Story-by-story digest", ""])
        per_article = 5

    source_spans: list[str] = []
    for index, article in enumerate(valid, start=1):
        page = article.get("page")
        try:
            page_number = int(page) if page is not None else None
        except (TypeError, ValueError):
            page_number = None
        raw = str(article.get("text") or "").strip()
        headline = str(article.get("headline") or "").strip()
        if headline:
            lines.append(f"### {headline} [Page {page_number}]" if page_number else f"### {headline}")
        else:
            lines.append(f"### Story {index} · Page {page_number}" if page_number else f"### Story {index}")
        body_lines = [line.strip() for line in raw.splitlines() if line.strip()]
        if headline and body_lines and _normalise(body_lines[0]) == _normalise(headline):
            body_lines = body_lines[1:]
        candidates = _ranked_verbatim_items(body_lines or [raw], per_article)
        if not candidates and raw:
            candidates = [raw]
        for candidate in candidates:
            source_spans.append(candidate)
            lines.append(f"- {_cite(candidate, page_number)}")
        lines.append("")

    lines.extend([
        "> This digest uses classified news-text candidates only. Advertisements and classifieds are kept separate. OCR and article boundaries can still be imperfect; verify names, dates, figures and quotations against the cited newspaper page.",
        "",
    ])
    result = "\n".join(lines).strip()
    for excerpt in source_spans:
        if not verify_source_excerpt("\n".join(str(item.get("text") or "") for item in valid), excerpt):
            raise RuntimeError("Newspaper summary grounding invariant failed; unsupported text was rejected.")
    return result
