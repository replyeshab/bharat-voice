# BharatVoice quality evaluation and release runbook

This runbook separates four things that are easy to conflate:

1. **Implementation tests** — deterministic tests that run in CI.
2. **Offline quality benchmarks** — require real, consented inputs and human-reviewed references.
3. **Provider smoke tests** — require live credentials, incur provider cost and must be run in the deployment environment.
4. **Browser acceptance tests** — require a real Chrome profile and supported video sites.

A green CI run is not an OCR accuracy result, a native-speaker translation rating, or a Chrome synchronization result.

## 1. Retrieval ranking and parameter evaluation

The evaluator is in `backend/app/evaluation/retrieval_tuning.py`. It runs BM25 and the configured one-factor-at-a-time parameter sweeps and reports Precision@5, Recall@5, MRR@5, NDCG@5, mean/p50/p95 latency, methods and per-language results.

Each JSONL row must contain:

```json
{
  "case_id": "stable-case-id",
  "split": "train",
  "language": "bn",
  "query": "human-authored query in the document language",
  "documents": [
    {
      "document_id": "stable-document-id",
      "document_name": "lecture.pdf",
      "text": "--- Page 1 ---\\nactual extracted document text"
    }
  ],
  "relevant_chunk_ids": ["stable-document-id:p1:c1"]
}
```

The relevant chunk IDs must be checked against the source and the retrieval chunking output by a human reviewer. Do not fabricate labels from a model's own answer. Keep all pages from one source document in one split; do not leak one document across train/dev/test.

From `backend/`:

```bash
python -m app.evaluation.retrieval_tuning --dataset /secure/path/retrieval.jsonl --split train --output retrieval-train.json
python -m app.evaluation.retrieval_tuning --dataset /secure/path/retrieval.jsonl --split dev --output retrieval-dev.json
python -m app.evaluation.retrieval_tuning --dataset /secure/path/retrieval.jsonl --split test --output retrieval-test.json
```

The default sweeps evaluate lexical/BM25 and other parameters supported by the active baseline. To explicitly include dense embeddings and cross-encoder reranking (and potentially download model weights), pass `--include-optional-model-paths`:

```bash
python -m app.evaluation.retrieval_tuning --dataset /secure/path/retrieval.jsonl --split train --include-optional-model-paths --output retrieval-hybrid-train.json
```

Use train/dev to select a configuration. Run the selected configuration once on the held-out test split. Do not select a configuration based on the test report. Compare the optional models to BM25 on the same cases, by language, and include latency and memory/resource observations before enabling them in production.

## 2. OCR, STEM formulas, matrices and layout

The scorer is `backend/app/evaluation/document_quality.py`. The JSONL input uses these optional annotation groups:

- Required: `language`, `reference_text`, `predicted_text`.
- Formula recognition: `reference_formulas`, `predicted_formulas` (ordered arrays).
- Matrices: `reference_matrices`, `predicted_matrices` (nested numeric/string arrays).
- Layout: `reference_regions`, `predicted_regions`, each with `kind` and `bbox: [x1,y1,x2,y2]`.

Run:

```bash
python -m app.evaluation.document_quality --dataset /secure/path/document-quality.jsonl --output document-quality.json --iou-threshold 0.5
```

CER/WER and formula/matrix/layout metrics are grouped by language. Formula comparison strips only display delimiters and whitespace; it deliberately preserves mathematical symbols, signs, brackets, exponents, subscripts and term order. Matrix accuracy preserves row/column position. Region metrics use one-to-one class-aware matching at the selected IoU threshold.

Do not use a Pix2Text/VLM agreement as ground truth. Formula references and region boxes must be reviewed against the original page image. Include unreadable/ambiguous cases and score abstention/review flags separately.

## 3. DOCX/PPTX extraction

The Office parser remains a local OOXML text extractor. It now also recovers common Word OMML formulas as explicitly labelled *formula candidates*, accessible image descriptions, PPTX chart text/data labels, SmartArt text where present, and slide speaker notes. This does not perform image OCR, infer diagram edges, or guarantee faithful extraction of embedded OLE equations and complex layouts.

The scorer is `backend/app/evaluation/office_quality.py`. Prepare a JSONL row per actual file:

```json
{
  "filename": "lecture.pptx",
  "path": "pptx/lecture.pptx",
  "reference_text": "human-checked reading-order text including reviewed table/chart/notes content"
}
```

Keep source documents under a controlled dataset root. Run:

```bash
python -m app.evaluation.office_quality --dataset /secure/path/office-eval.jsonl --root /secure/path/office-corpus --output office-eval.json
```

The reference text must be reviewed from the rendered source, not copied from the parser output. CER/WER are useful screening metrics but do not prove reading order, table-cell geometry, formula structure or chart semantics; those still require structured manual annotations and acceptance review.

## 4. Live video-clock accuracy

The scorer is `backend/app/evaluation/video_clock_metrics.py`. Each row records a manually observed expected interval and the interval returned by BharatVoice:

```json
{
  "scenario": "seek_resume",
  "expected_video_start_s": 120.0,
  "expected_video_end_s": 124.0,
  "predicted_video_start_s": 120.4,
  "predicted_video_end_s": 124.2
}
```

Missing/unmapped predictions should be JSON null. The report shows coverage, absolute timing error and signed bias by scenario. Run it with:

```bash
python -m app.evaluation.video_clock_metrics --dataset /secure/path/video-clock.jsonl --output video-clock.json
```

Use the checklist in [VIDEO_CLOCK_VALIDATION.md](VIDEO_CLOCK_VALIDATION.md). Capture browser version, operating system, site, media type, playback rate, scenario, expected clock and BharatVoice estimates. Test normal playback, pause/resume, 0.5x/1.25x/2x, seek forward/backward, source replacement, tab close/reopen, advertisements and long sessions. Repeat each scenario. Report coverage as well as error; a system that omits difficult timestamps can have low error but poor coverage.

## 5. Production preflight

From `backend/`, with the deployment's actual environment configured:

```bash
python -m app.ops.production_preflight
```

This checks production configuration, PostgreSQL connectivity, Alembic revision, Redis connectivity and the ARQ worker heartbeat. To additionally test the configured S3-compatible storage put/get/delete path:

```bash
python -m app.ops.production_preflight --probe-storage
```

The storage probe writes one short temporary object and deletes it in a `finally` block. Inspect the report and confirm cleanup. The script does not inspect bucket public-access policy, backup/restore policy, lifecycle rules, encryption defaults, provider quotas, provider billing or application-domain DNS/TLS. Verify those in the corresponding provider/control panels.

Then run provider-specific, billable smoke tests with a dedicated test account and test document/video. Record endpoint/model version, date, response code, request ID, latency and cost. Never paste credentials or user source content into CI logs.

## 6. Release record

Every accepted benchmark/release needs a run record containing:

- dataset ID/version, licence/consent basis, date and reviewer;
- number of documents/pages/questions/segments, languages and held-out source count;
- provider/model/version, configuration, extension build, prompt and parser versions;
- overall and per-language metrics with denominators;
- abstentions, parse failures, missing timestamp coverage and worst-performing scenarios;
- p50/p95 latency, provider errors and estimated spend;
- CI commit SHA, production deployment SHA and preflight JSON output;
- unresolved limitations and explicit release owner sign-off.

Until these records exist, report a capability as implemented or experimental—not quality-certified or production-ready.
