# BharatVoice learning quality benchmark and test criteria

This document defines how the team should decide whether an accuracy change is real. These are **acceptance targets**, not claimed measurements. No provider or model should be promoted based only on a demo or vendor benchmark.

## 1. Benchmark dataset design

Create a versioned, consented dataset with a stable document ID and source page/region IDs. Include:

- Searchable PDFs and scanned lecture notes and PDFs at multiple resolutions.
- Clean print, low contrast, skew, columns, tables, mixed scripts and noisy photographs.
- English and each supported Indian language, reported separately.
- Formula-heavy pages with fractions, roots, exponents, subscripts, Greek letters and operators.
- Matrices with different dimensions, sparse entries, negative values and decimal values.
- Worked examples where formulas and matrices depend on nearby topic context.
- Tables, diagrams and figure captions.
- Documents with ambiguous or genuinely unreadable regions, so abstention is tested too.

Keep documents from the same source in one split. Do not put pages from one document in both training and held-out evaluation sets. Store ground truth independently from model output.

## 2. Metrics and definitions

| Area | Metric | Measurement |
|---|---|---|
| OCR | Character error rate (CER) | Character edit distance / ground-truth character count |
| OCR | Word error rate (WER) | Word edit distance / ground-truth word count |
| Formula extraction | Exact match | Symbol-sensitive expression match after whitespace-only normalization |
| Formula extraction | Field completeness | Correct variable/unit, condition and topic-context fields |
| Matrix extraction | Dimension accuracy | Exact row and column count |
| Matrix extraction | Entry accuracy | Correct entries in the correct row/column positions |
| Provenance | Citation precision | Supported citations / all emitted citations |
| Provenance | Page recall | Required source pages cited / source pages expected for the claim |
| Retrieval | Recall@5, MRR@5, NDCG@5 | Use manually labelled relevant source chunks |
| Translation | Human adequacy and factual preservation | Native-speaker review, scored per language and content type |
| Reliability | Success rate and retry behavior | Repeatable tests for timeouts, malformed provider responses and storage failures |
| Operations | p50/p95 latency and cost | Record by pipeline stage and provider |

Do not normalize away mathematical symbols, signs, brackets, superscripts, subscripts or ordering when calculating formula exact match. Matrix entry comparison must preserve row and column positions.

## 3. Initial release gates

These are minimum proposed gates for a candidate release. Establish a baseline first; report every language separately.

1. **Structural invariants:** 100% of automated contract tests pass. Invalid page citations are removed; no citation may point to a page absent from the source; matrix row order and dimensions must survive parsing unchanged.
2. **learning-source OCR regression:** no supported-language CER may regress by more than 2 absolute percentage points against the current provider baseline on the same held-out pages. Report CER/WER and sample counts per language.
3. **Math fidelity:** formula exact-match and matrix dimension/entry accuracy must improve over baseline on the targeted math set. No unresolved symbol may be silently replaced with a guessed value. Any release claim must include exact-match counts and denominators.
4. **Citation quality:** target at least 98% citation precision on the reviewed Q&A set; every answer claim marked as source-grounded must be traceable to its cited page.
5. **Retrieval:** report Recall@5, MRR@5 and NDCG@5 overall and per language. A new retriever must beat the BM25 baseline on the agreed held-out set without a material low-resource-language regression.
6. **Translation:** native reviewers should score adequacy at least 4/5 on average per target language; names, dates, amounts, negation and technical notation must be checked as critical facts, not hidden inside an aggregate score.
7. **Reliability:** deterministic unit/integration tests for provider errors, timeouts, malformed JSON, storage failures and duplicate job submissions must pass. External provider smoke tests are separately labelled and never required for offline unit-test success.

A gate is **not measured** until its dataset, sample count, model/provider version, run date and raw results are recorded.

## 4. Automated software tests

Run the focused extraction suite:

~~~bash
cd backend
python -m pytest -q tests/test_education_summarizer.py
~~~

Run the complete backend suite:

~~~bash
python -m pytest -q tests
~~~

Run frontend checks:

~~~bash
cd frontend
npm run typecheck
npm run lint
npm run build
~~~

The CI backend job runs the backend pytest suite. The frontend job type-checks and builds the Next.js application. A green CI result verifies the configured checks for that commit; it does not certify OCR/translation quality.

## 5. Result record template

For every benchmark run, record:

- Dataset version and held-out document count.
- Languages, scripts, document types and page counts.
- Provider/model name and version, configuration and prompt version.
- CER/WER, formula exact match, matrix dimensions/entry accuracy.
- Citation precision/page recall, Recall@5, MRR@5 and NDCG@5.
- Native-speaker translation review scores and critical-fact errors.
- p50/p95 latency, cost per page/document and provider error rate.
- Regressions, abstentions, failures and examples requiring human review.

Do not report only an overall average. A good English score must not conceal poor Bengali, Assamese, Odia or other supported-language performance.
