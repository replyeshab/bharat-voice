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
- Handwritten notes covering print-like handwriting, cursive, mixed print/cursive, slanted writing, overwrites, arrows, margin annotations, crossed-out words and dense mathematical notation.
- Lecture frames from whiteboards, slide decks, screen shares, diagrams, code, handwritten derivations and low-resolution or motion-blurred content.

Keep documents from the same source in one split. Do not put pages from one document in both training and held-out evaluation sets. Store ground truth independently from model output.

## 2A. Layout, formula and visual-region evaluation

The document-intelligence pipeline must be evaluated separately from text summary
fluency. Build held-out pages with reviewed bounding boxes and formula ground truth.
Include GATE CSE mathematics, calculus, linear algebra, probability, algorithms,
circuit/network diagrams, block diagrams, charts, tables, handwritten notes and
ordinary photographed documents. Split by source document, not by page.

| Area | Metric | Measurement |
|---|---|---|
| Layout detection | Region precision / recall / F1 | Match predicted Formula, Figure, Table, Handwriting and Text regions to reviewed regions at a declared IoU threshold |
| Handwriting transcription | CER / WER by writing style | Compare literal transcription against human transcriptions; report separately for cursive, print-like, mixed scripts, marginalia and mathematical handwriting |
| Handwriting abstention | Unreadable-span precision / recall | Check whether uncertain regions are marked [unclear] instead of guessed; report false-abstention and missed-uncertainty rates |
| Region localization | IoU / mAP@0.5 | Compare predicted boxes with human-annotated boxes; report by region class |
| Formula recognition | Exact LaTeX match | Normalize whitespace and harmless wrapper delimiters only; preserve symbols, signs, grouping, order, superscripts and subscripts |
| Formula recognition | Normalized edit distance / CDM | Compare token/character edit distance on the exact formula corpus; publish normalization rules |
| Matrix recognition | Dimension exact match | Correct number of rows and columns |
| Matrix recognition | Entry accuracy | Exact entry values at their correct row and column positions |
| Visual descriptions | Label recall and relation F1 | Check labels, arrows, axes, node connections and table structure against source annotations |
| Generated concept maps | Node/edge precision and recall | Compare each concept and relationship with the notes and reviewed source evidence; reject unsupported causal links |
| Grounding | Unsupported-detail rate | Fraction of described labels/relationships not visible in the source crop |
| Selective routing | Vision-call rate | Candidate crops sent to the VLM divided by pages and total detected regions |
| Selective routing | Latency and cost per page | Report p50/p95 parse, local layout, crop, VLM and end-to-end times/cost separately |
| Human review | Review-needed recall | Fraction of genuinely ambiguous or wrong candidate equations flagged for review |

For formula comparisons, do not normalize away mathematical symbols, signs,
brackets, grouping, superscripts, subscripts, Greek letters or term order. A
candidate agreement between Pix2Text and a VLM is not ground truth; both can make
the same mistake. All critical formulas should be reviewed against the source image.

For the routing-efficiency claim, compare (a) VLM on every page against (b) selective
layout routing on the same held-out documents. Record total VLM images, pages,
p50/p95 latency, end-to-end failures and provider cost. Do not claim a fixed
percentage of pages avoided until it is measured on the actual document mix.

## 2B. Existing retrieval and OCR metrics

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

## 2C. Video transcript and learning evaluation

Evaluate realtime speech recognition and downstream learning separately. Build a
consented, human-reviewed set of lectures across supported languages, speaker
accents, speaking rates, classroom noise, technical vocabulary, code-switching and
multiple speaker conditions. Split by source lecture, not by transcript segment.

| Area | Metric | Measurement |
|---|---|---|
| Speech recognition | WER / CER | Compare source transcript segments against manually corrected reference transcripts, per language |
| Segmentation | Boundary precision / recall | Compare provider utterance boundaries with manually reviewed sentence/utterance boundaries |
| Audio offsets | Offset error | Compare captured-audio offsets with reference audio positions |
| Player-clock estimates | Coverage and absolute timing error | Compare sampled player-clock estimates with manually recorded currentTime references; report by pause, seek, playback-rate and source-change scenario |
| Visual frame sampling | Frame coverage / duplicate rate | Compare requested sample opportunities with successfully analysed frames, and detect duplicate or stale samples |
| Frame understanding | OCR CER/WER, label recall, relation F1 | Compare slide/whiteboard transcriptions and diagram observations with human-labelled frame references; report separately from audio ASR |
| Translation | Human adequacy and terminology preservation | Native-speaker review of technical terms, negation, names, units and formula words |
| Video summaries | Key-concept coverage and unsupported-detail rate | Compare summaries against reviewed lecture outlines, transcript evidence and sampled-frame ground truth |
| Video concept maps | Node/edge precision and unsupported-relation rate | Check generated concepts and arrows against reviewed lecture content; include visual-only concepts separately |
| Video Q&A | Citation precision and answer support | Review every cited speech segment or visual-frame observation, approximate video time and factual claim |
| Live reliability | Segment-loss rate and reconnect success | Exercise stop, disconnect, provider failure, browser close and long-running sessions |
| Voice-over latency | p50/p95 speech-to-speech latency | Measure from source utterance finalization to first translated audio playback |
| Synchronization | Drift after pause/seek/rate changes | Measure against the actual video media clock after synchronization is implemented |

Captured-audio offsets and sampled player-clock estimates are different measurements.
The extension records approximate player-clock references by sampling the active HTML
video element; these must be evaluated against manually recorded currentTime values
through pause, seek, playback-rate and source-change scenarios. They are not frame-
accurate timestamps or guaranteed seek positions. Frame-observation times are estimates
and must be reported separately from speech-segment timing.

## 3. Initial release gates

These are minimum proposed gates for a candidate release. Establish a baseline first; report every language separately.

1. **Structural invariants:** 100% of automated contract tests pass. Invalid page citations are removed; no citation may point to a page absent from the source; matrix row order and dimensions must survive parsing unchanged.
2. **learning-source OCR regression:** no supported-language CER may regress by more than 2 absolute percentage points against the current provider baseline on the same held-out pages. Report CER/WER and sample counts per language.
3. **Math fidelity:** formula exact-match, normalized edit distance, region localization and matrix dimension/entry accuracy must improve over baseline on the targeted math set. No unresolved symbol may be silently replaced with a guessed value. Any release claim must include exact-match counts and denominators. Candidate agreement is not a substitute for source review.
4. **Citation quality:** target at least 98% citation precision on the reviewed Q&A set; every answer claim marked as source-grounded must be traceable to its cited page.
5. **Retrieval:** report Recall@5, MRR@5 and NDCG@5 overall and per language. A new retriever must beat the BM25 baseline on the agreed held-out set without a material low-resource-language regression.
6. **Translation:** native reviewers should score adequacy at least 4/5 on average per target language; names, dates, amounts, negation and technical notation must be checked as critical facts, not hidden inside an aggregate score.
7. **Visual grounding:** report handwriting CER/WER, unreadable-span detection, visual label recall, relation F1, concept-map edge precision and unsupported visual-detail rate. Visual model output remains marked unverified until it meets the agreed human-review gates.
8. **Video frames:** report real-Chrome frame coverage, per-session cap behavior, frame OCR/diagram scores and timing error independently from speech recognition.
9. **Reliability:** deterministic unit/integration tests for provider errors, timeouts, malformed JSON, storage failures and duplicate job submissions must pass. External provider and browser smoke tests are separately labelled and never inferred from offline unit-test success.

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


## 6. Executable offline evaluators added

The repository now contains executable scorers for:

- Retrieval parameter sweeps and per-language Precision@5, Recall@5, MRR@5, NDCG@5 and latency: `backend/app/evaluation/retrieval_tuning.py`.
- OCR CER/WER, symbol-preserving LaTeX exact match/edit distance, matrix dimensions/entries and class-aware region IoU/precision/recall/F1: `backend/app/evaluation/document_quality.py`.
- DOCX/PPTX extraction CER/WER against manually reviewed text: `backend/app/evaluation/office_quality.py`.
- Video player-clock timestamp coverage, absolute error and signed bias by scenario: `backend/app/evaluation/video_clock_metrics.py`.

Use [QUALITY_EVALUATION_RUNBOOK.md](QUALITY_EVALUATION_RUNBOOK.md) for dataset schemas and commands and [VIDEO_CLOCK_VALIDATION.md](VIDEO_CLOCK_VALIDATION.md) for Chrome acceptance testing.

These tools do not supply the source corpus or human labels. No real-world dataset or benchmark result is bundled with the repository; therefore no measured accuracy claim is established by adding the scorers or passing their deterministic unit tests.


## 2D. STEM response integrity and false-positive accounting

The local vision adapter accepts only bounded task-shaped JSON. Free-form text is not
accepted as a formula transcription or diagram description when JSON parsing fails.
Handwriting transcription requires an explicit positive handwriting flag and a string
transcription. Formula candidates with unbalanced unescaped curly groups are withheld;
this is a structural sanity check only, **not** a full LaTeX parser or proof of
mathematical correctness. Confidence values outside the model's declared 0–1 range
are discarded rather than rescaled or treated as calibrated probabilities.

The page router explicitly recognizes matrix/formula layout labels, braced subscript
and superscript patterns, common matrix environments, and circuit/block/network/state
diagram labels. Routing recall must still be measured against reviewed region boxes;
a new heuristic is not evidence that every STEM region is detected.

For formula and matrix detection, report one-to-one exact-match **precision and
recall**. Every unmatched extra candidate is a false positive; every missed reference
is a false negative. Do not score only over reference items, because that can hide
hallucinated extra formulas or matrices. Formula exact matching normalizes whitespace
and harmless outer delimiters only; matrix matching preserves dimensions, row order,
column order and every entry. Include TP, FP, FN and sample counts in each report.

For engineering diagrams, annotate components, labels, junctions, connectors and
arrow directions separately. A nearby line is not proof of an electrical connection;
an arrowhead that cannot be read must be marked uncertain rather than assigned a
direction. Report component/label recall and relationship precision/recall separately.


## 2E. Derivation context coverage

Evaluate derivation explanations with source-disjoint pages containing multi-line
proofs, worked examples, formula definitions and the explanatory prose immediately
before and after each expression. Record **formula-page context recall**: the
fraction of formula-bearing source pages whose verbatim Paddle OCR text and
necessary same-page explanatory context are present in the tutor evidence window.
Also record source-page citation precision, step-support precision, omitted-step
rate, symbol-preservation errors and unsupported-algebra rate.

The context selector may prioritize only verbatim Paddle formula OCR. Unverified
Qwen/Pix2Text LaTeX candidates must not influence which source passages become
trusted evidence. If a page marker is missing or an OCR formula cannot be matched
to its own source page, keep the candidate in the human-review channel and do not
attach it as verified derivation evidence. Report global document coverage alongside
formula-page coverage; do not optimize one by silently dropping unrelated sections.
