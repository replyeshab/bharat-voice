# Accuracy-first implementation plan

**Branch:** feat/accuracy-foundation-ready  
**Scope:** Make existing BharatVoice document and learning workflows dependable before expanding formats, multimodal retrieval or UI/UX.

## Non-negotiable product requirements

1. Translation remains a core product capability.
2. Original source text and notation are preserved separately from translated output.
3. Every formula and matrix retains the topic context that explains it.
4. Uncertain OCR is surfaced as uncertain; missing symbols, matrix entries and dimensions are never guessed.
5. Generated claims retain page provenance wherever the source provides it.
6. Supplementary web evidence must remain distinguishable from uploaded-document evidence.

## Changes in this implementation slice

- Separates structured extraction from final-language synthesis in the educational summarizer prompt.
- Requests original source wording and exact technical notation during extraction.
- Adds matrix records with dimensions, ordered rows, associated formulas, topic context, source excerpt, uncertainty and source pages.
- Adds topic context and source excerpts to concepts, definitions, formulas, processes, worked examples and tables.
- Normalizes missing or malformed category arrays before downstream synthesis.
- Retains source-page sanitization.
- Adds parameterized regression tests for malformed model fields, non-object/invalid JSON responses, page provenance, matrix row order and prompt contract.
- Consolidates project setup and feature status into one root README.

This is a prompt/parser contract improvement. It does not add visual equation OCR, region-aware persistence, dense retrieval, diagram extraction, PPTX/DOCX ingestion or timestamped video notes.

## Milestones

### P0 — Baseline and extraction correctness
- Build the consented, manually labelled dataset described in ACCURACY_BENCHMARK.md.
- Measure CER/WER, formula exact match, matrix dimensions/entry accuracy, translation adequacy, citation precision, retrieval metrics, latency and cost.
- Add region-aware OCR representation while keeping flattened text backwards-compatible.
- Add integration tests for scanned/searchable PDFs, mixed scripts, tables, formulas, matrices and provider failures.

### P1 — Multilingual retrieval
- Preserve original-language and translated representations separately.
- Benchmark multilingual embeddings alongside BM25.
- Evaluate hybrid rank fusion and reranking against the same held-out question set.
- Validate cross-language question retrieval and page citations per language.

### P2 — Visual and additional formats
- Detect page figures and store original crops with coordinates.
- Use retrieved source crops plus text evidence for visual Q&A.
- Add native PPTX/DOCX extraction before rendering/OCR fallback.
- Link inline figures and explanations to source pages/slides.

### P3 — Video learning and synchronized speech
- Persist consented transcript segments with timestamps.
- Reuse the structured study pipeline for lecture notes.
- Add timestamp-grounded Q&A.
- Evaluate incremental translation/TTS, jitter buffering and media-clock drift.

### P4 — UI/UX
Return to interface redesign only after core workflows meet the quality and reliability gates.

## Model/provider selection policy

Keep Google Vision and the existing Bodhan adapter as baselines. Benchmark candidate OCR/math/layout providers on the same held-out dataset. Evaluate multilingual embeddings against BM25. Keep Sarvam translation integration while measuring translation quality separately. A provider is not promoted because it looks impressive on a demo; measure accuracy, latency, cost, privacy and operational fit first.

## Verification

From backend/:

~~~bash
python -m pytest -q tests/test_education_summarizer.py
python -m pytest -q tests
~~~

Provider-level accuracy requires the separate manually labelled benchmark. Unit tests cannot establish OCR or translation quality.
