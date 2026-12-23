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


def _newspaper_sentence_units(text: str) -> list[str]:
    """Split OCR paragraphs into readable source sentences without rewriting them."""
    units: list[str] = []
    abbreviations = re.compile(
        r"\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|e\.g|i\.e|no|u\.s|u\.k)\.$",
        re.IGNORECASE,
    )
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = re.split(r"(?<=[.!?।॥؟])\s+", line)
        merged: list[str] = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if merged and abbreviations.search(merged[-1]):
                merged[-1] = f"{merged[-1]} {part}"
            else:
                merged.append(part)
        units.extend(merged)
    return units


def _newspaper_sentence_tokens(value: str) -> set[str]:
    return {
        token.casefold()
        for token in TOKEN_RE.findall(value)
        if len(token) > 1
    }


def _select_newspaper_evidence(
    text: str,
    *,
    headline: str,
    limit: int,
) -> list[str]:
    """Select salient, non-redundant sentences; return exact source spans only."""
    sentences = _newspaper_sentence_units(text)
    if not sentences:
        return []

    stopwords = {
        "a", "an", "and", "are", "as", "at", "be", "been", "by", "for",
        "from", "had", "has", "have", "he", "her", "his", "in", "into",
        "is", "it", "its", "of", "on", "or", "said", "she", "that",
        "the", "their", "them", "there", "this", "to", "was", "were",
        "will", "with", "would", "after", "before", "about", "over",
        "under", "who", "which", "while", "when", "where", "what",
    }
    token_sets = [
        {token for token in _newspaper_sentence_tokens(sentence) if token not in stopwords}
        for sentence in sentences
    ]
    document_frequency: Counter[str] = Counter(
        token for token_set in token_sets for token in token_set
    )
    headline_tokens = {
        token for token in _newspaper_sentence_tokens(headline) if token not in stopwords
    }
    total = max(1, len(sentences))
    ranked: list[tuple[float, int, str, set[str]]] = []

    for index, (sentence, tokens) in enumerate(zip(sentences, token_sets)):
        if not tokens:
            continue
        lexical = sum(
            1.0 + (total - document_frequency[token]) / total
            for token in tokens
        ) / (len(tokens) ** 0.5)
        lead_bonus = 0.65 / (1.0 + index * 0.35)
        headline_overlap = (
            len(tokens & headline_tokens) / len(tokens | headline_tokens)
            if headline_tokens else 0.0
        )
        numeric_bonus = 0.22 if re.search(r"\d", sentence) else 0.0
        entity_bonus = 0.12 * len(re.findall(r"\b[A-Z][\w'-]{2,}\b", sentence))
        word_count = len(TOKEN_RE.findall(sentence))
        length_adjustment = 0.18 if 7 <= word_count <= 38 else (-0.2 if word_count < 5 else -0.08)
        score = lexical + lead_bonus + headline_overlap * 0.45 + numeric_bonus + entity_bonus + length_adjustment
        ranked.append((score, index, sentence, tokens))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[tuple[int, str, set[str]]] = []
    for _, index, sentence, tokens in ranked:
        if headline_tokens and len(tokens & headline_tokens) / max(1, len(tokens | headline_tokens)) >= 0.88:
            continue
        redundant = False
        for _, _, existing_tokens in chosen:
            overlap = len(tokens & existing_tokens) / max(1, min(len(tokens), len(existing_tokens)))
            if overlap >= 0.82:
                redundant = True
                break
        if redundant:
            continue
        chosen.append((index, sentence, tokens))
        if len(chosen) >= limit:
            break

    return [sentence for _, sentence, _ in sorted(chosen, key=lambda item: item[0])]


def verified_newspaper_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return article records rebuilt exclusively from trusted editorial OCR blocks."""
    valid: list[dict[str, Any]] = []
    for item in articles:
        if not isinstance(item, dict) or item.get("include_in_news") is False:
            continue
        classification = item.get("classification")
        if isinstance(classification, dict) and (
            classification.get("include_in_news") is False
            or classification.get("needs_review") is True
        ):
            continue

        raw = str(item.get("text") or "").strip()
        blocks = item.get("blocks")
        if isinstance(blocks, list) and blocks:
            verified_parts: list[str] = []
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                block_class = block.get("classification")
                verification = block.get("ocr_verification")
                if not isinstance(block_class, dict):
                    continue
                if block_class.get("include_in_news") is not True:
                    continue
                if block_class.get("needs_review") is True:
                    continue
                try:
                    confidence = float(block_class.get("confidence", 0))
                except (TypeError, ValueError):
                    confidence = 0.0
                if confidence < 0.75:
                    continue
                if not isinstance(verification, dict) or verification.get("status") != "corroborated":
                    continue
                block_text = str(block.get("text") or "").strip()
                if block_text:
                    verified_parts.append(block_text)
            raw = "\n".join(verified_parts).strip()
        if raw:
            valid.append({**item, "text": raw})
    return valid


def extract_verified_newspaper_text(articles: list[dict[str, Any]]) -> str:
    """Build the language-detection context from verified article blocks only."""
    verified = verified_newspaper_articles(articles)
    return "\n\n".join(
        f"--- Page {item.get('page', 1)} ---\n{str(item.get('text') or '').strip()}"
        for item in verified
    ).strip()


def summarize_newspaper_content(
    articles: list[dict[str, Any]],
    *,
    style: str = "quick",
) -> str:
    """Create an evidence-preserving, story-by-story newspaper digest.

    In production, articles carrying layout blocks are rebuilt only from blocks
    that are explicitly editorial, high-confidence, and independently OCR
    corroborated. Advertisement, classified, ambiguous, and unverified blocks
    are never included. Selected bullets are exact contiguous source spans.
    """
    if style not in {"quick", "detailed"}:
        raise ValueError("Choose quick or detailed newspaper digest mode.")

    valid = verified_newspaper_articles(articles)
    if not valid:
        raise ValueError(
            "No classified newspaper articles with independently verified editorial text are available. "
            "Review OCR and article classification before generating a digest."
        )

    lines = ["# Newspaper digest", ""]
    per_article = 2 if style == "quick" else 5
    if style == "quick":
        lines.extend(["## Main headlines and essential facts", ""])
    else:
        lines.extend(["## Story-by-story digest", ""])

    source_spans: list[tuple[str, str]] = []
    included_articles = 0
    for index, article in enumerate(valid, start=1):
        raw = str(article["text"]).strip()
        headline = str(article.get("headline") or "").strip()
        if headline and not verify_source_excerpt(raw, headline):
            headline = ""
        page = article.get("page")
        try:
            page_number = int(page) if page is not None else None
        except (TypeError, ValueError):
            page_number = None

        candidates = _select_newspaper_evidence(raw, headline=headline, limit=per_article)
        if not candidates:
            candidates = _newspaper_sentence_units(raw)[:1]
        if not candidates:
            continue

        included_articles += 1
        if headline:
            lines.append(f"### {headline} [Page {page_number}]" if page_number else f"### {headline}")
            source_spans.append((raw, headline))
        else:
            lines.append(f"### Story {index} · Page {page_number}" if page_number else f"### Story {index}")

        for candidate in candidates:
            source_spans.append((raw, candidate))
            lines.append(f"- {_cite(candidate, page_number)}")
        lines.append("")

    if included_articles == 0:
        raise ValueError("No readable, verified article sentences could be selected for the digest.")

    lines.extend([
        "> Evidence-preserving digest: each bullet is copied from the verified article text. "
        "Advertisements and classifieds are excluded. OCR, article boundaries and source reporting "
        "can still contain errors; check the cited page before relying on names, dates, figures or quotations.",
        "",
    ])
    result = "\n".join(lines).strip()
    for source_text, excerpt in source_spans:
        if not verify_source_excerpt(source_text, excerpt):
            raise RuntimeError("Newspaper summary grounding invariant failed; an unsupported excerpt was rejected.")
    return result
