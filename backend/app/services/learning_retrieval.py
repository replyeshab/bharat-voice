"""Ranked, provenance-preserving retrieval for BharatVoice learning sources.

BM25 remains the deterministic baseline. Dense embeddings and cross-encoder reranking
are optional, lazily loaded, and fail closed to the lexical baseline when unavailable.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

_PAGE_MARKER = re.compile(r"---\s*Page\s+(\d+)\s*---", re.IGNORECASE)
_TOKEN = re.compile(r"[\u0370-\u03FF]|[\w]+", re.UNICODE)
LOGGER = logging.getLogger(__name__)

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
class RetrievalParameters:
    """Inspectable ranking parameters; values are recorded in evaluation reports."""

    bm25_k1: float = 1.5
    bm25_b: float = 0.75
    bridge_term_weight: float = 0.65
    bridge_term_limit: int = 8
    rrf_constant: int = 60
    lexical_weight: float = 0.55
    dense_weight: float = 0.45
    dense_min_similarity: float = 0.15
    reranker_weight: float = 0.35
    candidate_multiplier: int = 4
    dense_enabled: bool = False
    reranker_enabled: bool = False
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    reranker_model: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"

    def __post_init__(self) -> None:
        if self.bm25_k1 <= 0:
            raise ValueError("bm25_k1 must be positive")
        if not 0 <= self.bm25_b <= 1:
            raise ValueError("bm25_b must be between 0 and 1")
        if self.bridge_term_weight < 0:
            raise ValueError("bridge_term_weight cannot be negative")
        if self.bridge_term_limit < 0 or self.rrf_constant <= 0 or self.candidate_multiplier < 1:
            raise ValueError("Retrieval limits and RRF constant are invalid")
        for name, value in (
            ("lexical_weight", self.lexical_weight),
            ("dense_weight", self.dense_weight),
            ("dense_min_similarity", self.dense_min_similarity),
            ("reranker_weight", self.reranker_weight),
        ):
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.lexical_weight + self.dense_weight == 0:
            raise ValueError("At least one of lexical_weight or dense_weight must be positive")

    @classmethod
    def from_settings(cls) -> "RetrievalParameters":
        # Import lazily so the pure evaluation helpers can be used independently.
        from app.core.config import settings

        return cls(
            bm25_k1=settings.retrieval_bm25_k1,
            bm25_b=settings.retrieval_bm25_b,
            bridge_term_weight=settings.retrieval_bridge_term_weight,
            bridge_term_limit=settings.retrieval_bridge_term_limit,
            rrf_constant=settings.retrieval_rrf_constant,
            lexical_weight=settings.retrieval_lexical_weight,
            dense_weight=settings.retrieval_dense_weight,
            dense_min_similarity=settings.retrieval_dense_min_similarity,
            reranker_weight=settings.retrieval_reranker_weight,
            candidate_multiplier=settings.retrieval_candidate_multiplier,
            dense_enabled=settings.retrieval_dense_enabled,
            reranker_enabled=settings.retrieval_reranker_enabled,
            embedding_model=settings.retrieval_embedding_model,
            reranker_model=settings.retrieval_reranker_model,
        )


@dataclass(frozen=True)
class EvidenceChunk:
    reference_id: int
    page_number: int | None
    text: str
    score: float
    document_id: str | None = None
    document_name: str | None = None
    chunk_id: str | None = None
    retrieval_method: str = "bm25"
    bm25_score: float = 0.0
    dense_score: float | None = None
    reranker_score: float | None = None


def _tokens(text: str) -> list[str]:
    """Tokenize prose and math without discarding variables or numeric constants."""
    output: list[str] = []
    for raw_token in _TOKEN.findall(text or ""):
        token = raw_token.casefold()
        # Uppercase one-letter symbols (A, X, V) are common matrix/vector names;
        # lowercase a/i remain ordinary English stop words.
        is_uppercase_symbol = len(raw_token) == 1 and raw_token.isupper()
        if token not in _STOP_WORDS or is_uppercase_symbol or token.isdigit():
            output.append(token)
    return output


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


@lru_cache(maxsize=2)
def _load_embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


@lru_cache(maxsize=2)
def _load_reranker_model(model_name: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


def _dense_similarities(question: str, texts: list[str], model_name: str) -> list[float] | None:
    try:
        model = _load_embedding_model(model_name)
        vectors = model.encode(
            [question, *texts],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        query_vector = vectors[0]
        return [float(value) for value in vectors[1:] @ query_vector]
    except Exception as exc:  # Optional model and model weights may be absent on small hosts.
        LOGGER.warning("Dense retrieval unavailable; falling back to BM25: %s", exc)
        return None


def _reranker_scores(
    question: str, texts: list[str], model_name: str
) -> list[float] | None:
    try:
        model = _load_reranker_model(model_name)
        raw_scores = model.predict(
            [(question, text) for text in texts],
            show_progress_bar=False,
        )
        values = [float(value) for value in raw_scores]
        if not values:
            return []
        # Min-max normalization is stable for both logits and single-class models.
        minimum, maximum = min(values), max(values)
        if math.isclose(minimum, maximum):
            return [0.5 for _ in values]
        return [(value - minimum) / (maximum - minimum) for value in values]
    except Exception as exc:
        LOGGER.warning("Cross-encoder reranking unavailable; retaining fused order: %s", exc)
        return None


def _rank_chunks(
    chunks: list[tuple[int, str, str, str, str]],
    question: str,
    limit: int,
    parameters: RetrievalParameters | None = None,
) -> list[EvidenceChunk]:
    params = parameters or RetrievalParameters.from_settings()
    query_terms = _tokens(question)
    if not chunks:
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
                denominator = term_frequency + params.bm25_k1 * (
                    1.0 - params.bm25_b
                    + params.bm25_b * lengths[index] / max(1.0, average_length)
                )
                score += query_weight * inverse_frequency * (
                    term_frequency * (params.bm25_k1 + 1.0) / denominator
                )
            scores.append(score)
        return scores

    lexical_scores = score_terms(Counter(query_terms)) if query_terms else [0.0] * len(chunks)
    first_pass_order = sorted(
        (index for index, score in enumerate(lexical_scores) if score > 0),
        key=lambda index: lexical_scores[index],
        reverse=True,
    )

    # Expansion terms bridge related passages without replacing the original query.
    bridge_terms: Counter[str] = Counter()
    if first_pass_order and params.bridge_term_limit:
        query_set = set(query_terms)
        rarity_limit = max(2, math.ceil(len(chunks) * 0.12))
        for index in first_pass_order[:3]:
            for term in tokenized[index]:
                if term in query_set or document_frequency[term] > rarity_limit:
                    continue
                if len(term) > 2 or term.isdigit():
                    bridge_terms[term] += 1
        bridge_terms = Counter(dict(bridge_terms.most_common(params.bridge_term_limit)))
    bridge_scores = (
        score_terms(Counter({term: 0.55 for term in bridge_terms}))
        if bridge_terms else [0.0] * len(chunks)
    )
    bm25_scores = [
        lexical_scores[index] + params.bridge_term_weight * bridge_scores[index]
        for index in range(len(chunks))
    ]
    lexical_order = sorted(
        (index for index, score in enumerate(bm25_scores) if score > 0),
        key=lambda index: bm25_scores[index],
        reverse=True,
    )

    dense_scores = (
        _dense_similarities(question, [item[3] for item in chunks], params.embedding_model)
        if params.dense_enabled else None
    )
    if dense_scores is not None:
        dense_order = sorted(
            (index for index, score in enumerate(dense_scores) if score >= params.dense_min_similarity),
            key=lambda index: dense_scores[index],
            reverse=True,
        )
    else:
        dense_order = []

    # Reciprocal rank fusion makes lexical and semantic rankings comparable without
    # pretending their raw BM25 and cosine scores share a scale.
    fused_scores = [0.0] * len(chunks)
    if dense_scores is None:
        for rank, index in enumerate(lexical_order, 1):
            fused_scores[index] = bm25_scores[index]
    else:
        for rank, index in enumerate(lexical_order, 1):
            fused_scores[index] += params.lexical_weight / (params.rrf_constant + rank)
        for rank, index in enumerate(dense_order, 1):
            fused_scores[index] += params.dense_weight / (params.rrf_constant + rank)

    fused_order = sorted(
        (index for index, score in enumerate(fused_scores) if score > 0),
        key=lambda index: fused_scores[index],
        reverse=True,
    )
    if not fused_order:
        return []

    reranker_scores: list[float] | None = None
    rerank_order = fused_order
    if params.reranker_enabled:
        candidate_count = min(
            len(fused_order),
            max(limit, limit * params.candidate_multiplier),
        )
        candidates = fused_order[:candidate_count]
        candidate_scores = _reranker_scores(
            question, [chunks[index][3] for index in candidates], params.reranker_model
        )
        if candidate_scores is not None:
            reranker_scores = [0.0] * len(chunks)
            for index, score in zip(candidates, candidate_scores):
                reranker_scores[index] = score
            rerank_order = sorted(candidates, key=lambda index: reranker_scores[index], reverse=True)
            max_fused = max(fused_scores[index] for index in candidates) or 1.0
            final_scores = [0.0] * len(chunks)
            for index in candidates:
                normalized_fused = fused_scores[index] / max_fused
                final_scores[index] = (
                    (1.0 - params.reranker_weight) * normalized_fused
                    + params.reranker_weight * reranker_scores[index]
                )
            rerank_order = sorted(candidates, key=lambda index: final_scores[index], reverse=True)
        else:
            final_scores = fused_scores
    else:
        final_scores = fused_scores

    selected = rerank_order[: max(1, min(limit, 12))]
    method = (
        "hybrid_reranked" if reranker_scores is not None and dense_scores is not None
        else "bm25_reranked" if reranker_scores is not None
        else "hybrid" if dense_scores is not None
        else "bm25"
    )
    results: list[EvidenceChunk] = []
    for rank, index in enumerate(selected, 1):
        page, document_id, document_name, text, chunk_id = chunks[index]
        results.append(
            EvidenceChunk(
                reference_id=rank,
                page_number=page,
                text=text,
                score=round(final_scores[index], 6),
                document_id=document_id or None,
                document_name=document_name or None,
                chunk_id=chunk_id or None,
                retrieval_method=method,
                bm25_score=round(bm25_scores[index], 6),
                dense_score=round(dense_scores[index], 6) if dense_scores is not None else None,
                reranker_score=round(reranker_scores[index], 6) if reranker_scores is not None else None,
            )
        )
    return results


def _make_chunk_id(document_id: str, page: int, chunk_index: int) -> str:
    safe_document_id = re.sub(r"[^A-Za-z0-9_.:-]", "_", document_id)[:80] or "document"
    return f"{safe_document_id}:p{page}:c{chunk_index}"


def retrieve_evidence(
    document_text: str,
    question: str,
    limit: int = 5,
    *,
    parameters: RetrievalParameters | None = None,
    source_id: str = "document",
) -> list[EvidenceChunk]:
    """Retrieve and rank passages from one source, retaining stable local chunk IDs."""
    chunks = []
    for index, (page, text) in enumerate(chunk_document_text(document_text), 1):
        chunks.append((
            page or 1, "", "", text, _make_chunk_id(source_id, page or 1, index)
        ))
    return _rank_chunks(chunks, question, limit, parameters)


def retrieve_evidence_across_documents(
    documents: list[EvidenceDocument],
    question: str,
    *,
    page_ranges: dict[str, tuple[int, int]] | None = None,
    limit: int = 8,
    parameters: RetrievalParameters | None = None,
) -> list[EvidenceChunk]:
    """Retrieve globally ranked passages across selected documents with provenance."""
    ranges = page_ranges or {}
    chunks: list[tuple[int, str, str, str, str]] = []
    for document_index, document in enumerate(documents, 1):
        selected_text = document.text
        page_range = ranges.get(document.document_id or "")
        if page_range:
            selected_text = select_page_range(document.text, *page_range)
        for chunk_index, (page, text) in enumerate(chunk_document_text(selected_text), 1):
            stable_doc_id = document.document_id or document.document_name or f"document-{document_index}"
            chunks.append((
                page or 1,
                document.document_id or "",
                document.document_name or "",
                text,
                _make_chunk_id(stable_doc_id, page or 1, chunk_index),
            ))
    return _rank_chunks(chunks, question, limit, parameters)
