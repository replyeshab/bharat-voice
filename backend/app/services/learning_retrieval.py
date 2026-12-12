"""Grounded retrieval helpers for BharatVoice learning materials."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

_PAGE_MARKER = re.compile(r"---\s*Page\s+(\d+)\s*---", re.IGNORECASE)
_TOKEN = re.compile(r"[\w]+", re.UNICODE)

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
class EvidenceDocument:
    document_id: str | None
    document_name: str | None
    text: str


@dataclass(frozen=True)
class EvidenceChunk:
    reference_id: int
    page_number: int | None
    text: str
    score: float
    document_id: str | None = None
    document_name: str | None = None


def _tokens(text: str) -> list[str]:
    return [
        token.casefold()
        for token in _TOKEN.findall(text)
        if len(token) > 1 and token.casefold() not in _STOP_WORDS
    ]


def _page_sections(text: str) -> list[tuple[int, str]]:
    matches = list(_PAGE_MARKER.finditer(text or ""))
    if not matches:
        return [(1, text or "")]

    sections: list[tuple[int, str]] = []
    prefix = (text or "")[: matches[0].start()].strip()
    if prefix:
        sections.append((1, prefix))
    for index, marker in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        try:
            page_number = int(marker.group(1))
        except (ValueError, TypeError):
            page_number = index + 1
        sections.append((page_number, text[marker.end():end].strip()))
    return sections


def document_page_count(text: str) -> int:
    """Return the highest OCR page marker, or one for unmarked text and images."""
    return max((page for page, _ in _page_sections(text)), default=1)


def select_page_range(text: str, first_page: int, last_page: int) -> str:
    """Keep only the selected inclusive page range, preserving page markers."""
    if first_page < 1 or last_page < first_page:
        raise ValueError("Page ranges must start at 1 or later and end after they start.")
    selected = [
        (page, content)
        for page, content in _page_sections(text)
        if first_page <= page <= last_page
    ]
    if not selected:
        return ""
    if len(selected) == 1 and document_page_count(text) == 1:
        return selected[0][1]
    return "\n\n".join(f"--- Page {page} ---\n{content}" for page, content in selected)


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


def chunk_document_text(text: str, max_chars: int = 1150) -> list[tuple[int | None, str]]:
    """Split each document paragraph into an evidence unit and retain its PDF page."""
    chunks: list[tuple[int | None, str]] = []
    for page, section in _page_sections(text):
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", section) if part.strip()]
        for paragraph in paragraphs:
            for piece in _split_long_paragraph(paragraph, max_chars):
                if piece:
                    chunks.append((page, piece))
    return chunks


def _rank_chunks(
    chunks: list[tuple[int, str, str, str, str]],
    question: str,
    limit: int,
) -> list[EvidenceChunk]:
    query_terms = _tokens(question)
    if not chunks or not query_terms:
        return []

    tokenized = [_tokens(text) for _, _, _, text, _ in chunks]
    frequencies = [Counter(tokens) for tokens in tokenized]
    lengths = [len(tokens) for tokens in tokenized]
    average_length = sum(lengths) / max(1, len(lengths))
    document_frequency: Counter[str] = Counter()
    for chunk_frequencies in frequencies:
        document_frequency.update(chunk_frequencies.keys())

    def score_terms(terms: Counter[str]) -> list[float]:
        scores: list[float] = []
        k1 = 1.5
        b = 0.75
        for index, frequency in enumerate(frequencies):
            score = 0.0
            for term, query_weight in terms.items():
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
                score += query_weight * inverse_frequency * (
                    term_frequency * (k1 + 1.0) / denominator
                )
            scores.append(score)
        return scores

    first_pass_scores = score_terms(Counter(query_terms))
    first_pass_order = sorted(
        (index for index, score in enumerate(first_pass_scores) if score > 0),
        key=lambda index: first_pass_scores[index],
        reverse=True,
    )
    if not first_pass_order:
        return []

    # Second pass: use rare terms found in the strongest passages as bridge terms.
    # This lets a question retrieve related passages that mention the same person,
    # place, date or project even when the original question uses different words.
    query_set = set(query_terms)
    bridge_terms: Counter[str] = Counter()
    rarity_limit = max(2, math.ceil(len(chunks) * 0.12))
    for index in first_pass_order[:3]:
        for term in tokenized[index]:
            if term in query_set or document_frequency[term] > rarity_limit:
                continue
            if len(term) > 2 or term.isdigit():
                bridge_terms[term] += 1
    bridge_terms = Counter(dict(bridge_terms.most_common(8)))
    bridge_scores = score_terms(Counter({term: 0.55 for term in bridge_terms})) if bridge_terms else [0.0] * len(chunks)
    combined_scores = [
        first_pass_scores[index] + 0.65 * bridge_scores[index]
        for index in range(len(chunks))
    ]
    ranked = sorted(
        (index for index, score in enumerate(combined_scores) if score > 0),
        key=lambda index: combined_scores[index],
        reverse=True,
    )[: max(1, min(limit, 12))]
    return [
        EvidenceChunk(
            reference_id=rank + 1,
            page_number=chunks[index][0],
            text=chunks[index][3],
            score=round(combined_scores[index], 4),
            document_id=chunks[index][1] or None,
            document_name=chunks[index][2] or None,
        )
        for rank, index in enumerate(ranked)
    ]


def retrieve_evidence(
    document_text: str,
    question: str,
    limit: int = 5,
) -> list[EvidenceChunk]:
    """Rank learning-material passages with two-pass BM25; never add external facts."""
    chunks = [
        (page or 1, "", "", text, "")
        for page, text in chunk_document_text(document_text)
    ]
    return _rank_chunks(chunks, question, limit)


def retrieve_evidence_across_documents(
    documents: list[EvidenceDocument],
    question: str,
    *,
    page_ranges: dict[str, tuple[int, int]] | None = None,
    limit: int = 8,
) -> list[EvidenceChunk]:
    """Rank passages across owned documents with globally comparable scores."""
    ranges = page_ranges or {}
    chunks: list[tuple[int, str, str, str, str]] = []
    for document in documents:
        selected_text = document.text
        page_range = ranges.get(document.document_id or "")
        if page_range:
            selected_text = select_page_range(document.text, *page_range)
        for page, text in chunk_document_text(selected_text):
            chunks.append((
                page or 1,
                document.document_id or "",
                document.document_name or "",
                text,
                "",
            ))
    return _rank_chunks(chunks, question, limit)
