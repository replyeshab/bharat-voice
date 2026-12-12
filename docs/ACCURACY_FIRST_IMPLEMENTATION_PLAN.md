# Accuracy-First Development Plan

**Working branch:** `feat/document-accuracy-foundation`

**Scope:** Improve the reliability of the existing Learning Studio before adding PPT/DOCX ingestion, multimodal retrieval, lecture intelligence or UI/UX redesign.

## Product requirements that are non-negotiable

1. Multilingual translation remains a core product capability, not an optional enhancement.
2. Original source text and notation must remain available and must never be overwritten by translated output.
3. Formulas and matrices must remain associated with the topic, definition, derivation or worked example that gives them meaning.
4. Uncertain OCR must be surfaced as uncertain; the model must not silently invent missing symbols, matrix entries, dimensions or derivation steps.
5. Generated claims must retain page-level provenance wherever the source provides it.
6. External search results, when added, must be labelled as supplementary evidence and kept distinct from uploaded-document evidence.

## What this branch changes now

The educational summarizer's map/extraction prompt now explicitly separates extraction from translation:

- The extraction stage preserves source-language wording and original technical notation.
- The final synthesis stage remains responsible for producing the requested response language.
- Formula records carry topic context, a source excerpt when readable, assumptions, units and uncertainty.
- Matrix records carry dimensions, ordered row entries, associated formula, topic context, source excerpt and uncertainty.
- The parser normalizes missing or malformed category fields to empty arrays and continues to sanitize page references against actual source pages.
- Tests cover source-language preservation, matrix row order, formula context and page-reference filtering.

This is a prompt-and-contract improvement. It does **not** make the current OCR engine detect visual equations or recover matrices from page images. It does not yet add a region database or multimodal retrieval.

## Existing capabilities to reuse

- Google Vision and Bodhan OCR adapters.
- Existing PDF rendering and searchable-PDF text extraction.
- Existing Sarvam translation and chat client.
- Structured study summarization and its map/reduce flow.
- BM25 document retrieval, page citations and claim-to-citation checks.
- Existing PostgreSQL, SQLAlchemy, Alembic, Redis/ARQ and private storage foundations.
- Existing video dubbing and experimental browser live-translation workflows.

Avoid replacing these before a benchmark demonstrates a measurable quality or reliability improvement.

## Implementation sequence

### Milestone 1 — Establish measurable accuracy baselines

- Build a small, consented benchmark of printed notes, scanned notes, mixed-subject pages, formula-heavy pages, matrices, tables and diagrams.
- Record source language, page number, region type and human-verified expected transcription.
- Measure OCR CER/WER, formula exact-match, matrix dimension/entry accuracy, page citation correctness, translation adequacy and end-to-end latency/cost.
- Keep a provider/model comparison report; do not choose a model based on vendor benchmark scores alone.

**Acceptance:** repeatable evaluation command and a baseline report for current Google Vision/Bodhan workflows.

### Milestone 2 — Region-aware ingestion

- Preserve provider-native layout/bounding-box data where available.
- Represent pages as ordered regions (heading, paragraph, list, table, equation, figure, handwriting/unknown).
- Retain original page image/crop references and coordinates.
- Keep flattened OCR text as a backward-compatible view for current news and Q&A paths.
- Add page/region provenance and confidence/uncertainty fields.

**Acceptance:** a mixed-content page is represented as distinct regions with stable page references; existing news OCR and Q&A regression tests continue to pass.

### Milestone 3 — Mathematical fidelity

- Evaluate a specialist math OCR candidate against the same ground-truth pages; do not route every page through it by default.
- Store formula LaTeX/source notation separately from translated explanation.
- Store matrices as dimensions plus ordered entries, and link them to the relevant topic and source region.
- Validate matrix dimensions and entry counts deterministically.
- Flag uncertain symbols and entries for review rather than guessing.

**Acceptance:** formula and matrix exact-match metrics improve over the baseline without regressions in ordinary text OCR.

### Milestone 4 — Multilingual knowledge and retrieval

- Preserve original-language text and create separate translated representations.
- Add multilingual dense retrieval alongside BM25, then compare hybrid rank fusion and reranking on a labelled question set.
- Retrieve formulas, tables and figure metadata together with their related text.
- Translate answers into the user's requested language while preserving source evidence and technical notation.

**Acceptance:** English-source questions can be asked in Bengali/Hindi and retrieve the correct source passages, with validated page citations and notation.

### Milestone 5 — Multimodal and additional formats

- Add original figure extraction and visual understanding.
- Add PPTX native extraction before OCR; use slide rendering for image-heavy content.
- Add DOCX native extraction while retaining tables, images, headings and relationships.
- Add timestamped video transcripts and lecture Q&A after document evidence quality is stable.

**Acceptance:** a common evidence format supports PDF, PPTX, DOCX, images and eventually timestamped video segments.

## Model selection policy

- Keep Google Vision as the current OCR baseline.
- Benchmark PaddleOCR-VL as a document-parsing candidate.
- Benchmark Sarvam Vision on Indian-language and mixed-script material where available.
- Evaluate Mathpix only on formula-heavy pages/regions where it can add measurable value.
- Evaluate multilingual embeddings and rerankers against BM25 using the same held-out questions.
- Use a vision-language model for visual interpretation, not as an unverified replacement for OCR.
- Keep Sarvam Translate as the current translation integration while testing translation quality separately by language and content type.

No model should be added to the production path solely because of a public benchmark score. Measure quality, latency, operating cost, privacy constraints and deployment requirements first.

## Explicitly out of scope for this phase

- Major UI/UX redesign.
- New gamification, flashcards or social features.
- Replacing the existing OCR provider before benchmark results exist.
- Claiming visual diagram retrieval, robust handwritten math recognition, synchronized live dubbing, PPT/DOCX support or production-grade multimodal RAG before implementation and tests exist.

## Verification

Run from `backend/`:

```bash
python -m pytest -q tests/test_education_summarizer.py
python -m pytest -q tests
```

The branch should also pass the existing frontend checks if frontend files are later changed. Provider-dependent accuracy requires real benchmark documents and human-reviewed ground truth; unit tests alone cannot establish OCR or translation quality.
