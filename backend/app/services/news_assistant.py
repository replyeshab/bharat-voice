"""Grounded retrieval helpers for Bharat Voice's newspaper assistant."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass


_PAGE_MARKER = re.compile(r"---\\s*Page\\s+(\\d+)\\s*---", re.IGNORECASE)
_TOKEN = re.compile(r"[\\w]+", re.UNICODE)

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but",
    "by", "for", "from", "had", "has", "have", "he", "her", "hers",
    "him", "his", "i", "if", "in", "into", "is", "it", "its", "me",
    "my", "of", "on", "or", "our", "ours", "she", "so", "that",
    "the", "their", "them", "they", "this", "to", "us", "was", "we",
    "were", "what", "when", "where", "which", "who", "whom", "why",
    "will", "with", "you", "your",
}


@dataclass(frozen=True)
class EvidenceChunk:
    reference_id: int
    page_number: int | None
    text: str
    score: float


def _tokens(text: str) -> list[str]:
    return [
        token.casefold()
        for token in _TOKEN.findall(text)
        if len(token) > 1 and token.casefold() not in _STOP_WORDS
    ]


def _split_long_paragraph(paragraph: str, limit: int) -> list[str]:
    remaining = paragraph.strip()
    pieces: list[str] = []
    while len(remaining) > limit:
        cut = max(
            remaining.rfind("।", 0, limit),
            remaining.rfind(". ", 0, limit),
            remaining.rfind("? ", 0, limit),
            remaining.rfind("! ", 0, limit),
            remaining.rfind(" ", 0, limit),
        )
        if cut < limit // 2:
            cut = limit
        else:
            cut += 1
        piece = remaining[:cut].strip()
        if piece:
            pieces.append(piece)
        remaining = remaining[cut:].strip()
    if remaining:
        pieces.append(remaining)
    return pieces


def chunk_article(text: str, max_chars: int = 1150) -> list[tuple[int | None, str]]:
    """Split OCR text into paragraph-aware evidence chunks and retain PDF page numbers."""
    chunks: list[tuple[int | None, str]] = []
    current_page: int | None = None
    current_parts: list[str] = []
    current_length = 0

    def flush() -> None:
        nonlocal current_parts, current_length
        if current_parts:
            value = "\\n\\n".join(current_parts).strip()
            if value:
                chunks.append((current_page, value))
        current_parts = []
        current_length = 0

    sections = _PAGE_MARKER.split(text or "")
    if len(sections) == 1:
        page_sections = [(None, sections[0])]
    else:
        page_sections = []
        for index in range(1, len(sections), 2):
            try:
                page = int(sections[index])
            except (ValueError, TypeError):
                page = None
            page_sections.append((page, sections[index + 1] if index + 1 < len(sections) else ""))
        if sections[0].strip():
            page_sections.insert(0, (None, sections[0]))

    for page, section in page_sections:
        if page != current_page:
            flush()
            current_page = page
        paragraphs = [part.strip() for part in re.split(r"\\n\\s*\\n", section) if part.strip()]
        for paragraph in paragraphs:
            # A line-wrapped OCR block without blank lines still gets readable sentence boundaries.
            pieces = _split_long_paragraph(paragraph, max_chars)
            for piece in pieces:
                if current_parts and current_length + len(piece) + 2 > max_chars:
                    flush()
                current_parts.append(piece)
                current_length += len(piece) + 2
    flush()
    return chunks


def retrieve_evidence(
    document_text: str,
    question: str,
    limit: int = 5,
) -> list[EvidenceChunk]:
    """Rank newspaper passages with BM25; no semantic/vector claims or external data."""
    chunks = chunk_article(document_text)
    query_terms = _tokens(question)
    if not chunks or not query_terms:
        return []

    tokenized = [_tokens(text) for _, text in chunks]
    frequencies = [Counter(tokens) for tokens in tokenized]
    lengths = [len(tokens) for tokens in tokenized]
    average_length = sum(lengths) / max(1, len(lengths))
    document_frequency: Counter[str] = Counter()
    for frequencies_for_chunk in frequencies:
        document_frequency.update(frequencies_for_chunk.keys())

    k1 = 1.5
    b = 0.75
    scored: list[tuple[float, int]] = []
    for index, frequency in enumerate(frequencies):
        score = 0.0
        for term in set(query_terms):
            term_frequency = frequency.get(term, 0)
            if not term_frequency:
                continue
            df = document_frequency[term]
            inverse_frequency = math.log(
                1.0 + (len(chunks) - df + 0.5) / (df + 0.5)
            )
            denominator = term_frequency + k1 * (
                1.0 - b + b * lengths[index] / max(1.0, average_length)
            )
            score += inverse_frequency * (
                term_frequency * (k1 + 1.0) / denominator
            )
        if score > 0:
            scored.append((score, index))

    ranked = sorted(scored, key=lambda item: item[0], reverse=True)[: max(1, min(limit, 8))]
    return [
        EvidenceChunk(
            reference_id=rank + 1,
            page_number=chunks[index][0],
            text=chunks[index][1],
            score=round(score, 4),
        )
        for rank, (score, index) in enumerate(ranked)
    ]
