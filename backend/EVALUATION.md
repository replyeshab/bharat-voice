# BharatVoice RAG evaluation

This offline harness evaluates retrieval quality and aggregates **human-reviewed**
answer labels. It is deliberately separate from OCR, translation, speech synthesis,
and provider calls, so those services are not invoked during unit tests.

## JSONL schema

One case per line. Chunk IDs should identify the retrieved text/page fragments from the
actual document pipeline.

```json
{"case_id":"bn-news-001","document_id":"newspaper-2026-01","question":"What date is mentioned?","language":"bn","relevant_chunk_ids":["p4-c2"],"retrieved_chunk_ids":["p4-c2","p1-c1"],"latency_ms":83.2,"human_review":{"faithful":true,"answer_relevant":true,"citation_supported":true}}
```

The `human_review` fields are optional booleans. Leave a field out or set it to null
until a reviewer has inspected the answer against the source page. Do not auto-fill
these labels from model output.

## Run unit tests

From `backend`:

```bash
python -m unittest discover -s tests -p "test_*evaluation*.py" -v
```

## Run a benchmark

From `backend`:

```bash
python -c "from app.evaluation.metrics import evaluate_jsonl; import json; print(json.dumps(evaluate_jsonl('tests/fixtures/rag_eval.jsonl', k=5), indent=2))"
```

The report contains Precision@5, Recall@5, MRR@5, NDCG@5, mean measured retrieval
latency, and the count of human-reviewed faithfulness, answer-relevance, and citation
support labels. Rates include only cases with an actual boolean review label.

## Evaluation protocol

1. Build a representative set of questions across supported languages, document types,
   and scanned/searchable PDFs.
2. Manually label relevant page/chunk IDs from the source document.
3. Run the same held-out questions against the retrieval configuration being evaluated.
4. Have a reviewer compare each generated answer and its citations with the original
   page, recording the three human-review labels.
5. Report per-language and overall results; do not hide low-resource-language failures
   inside a single aggregate score.

OCR character accuracy, translation quality, and speech quality are separate tasks and
are not measured by this RAG harness.


## More quality evaluators

See [the quality evaluation runbook](../docs/QUALITY_EVALUATION_RUNBOOK.md) for retrieval parameter sweeps, OCR/math/layout, Office extraction and video-clock evaluation commands. Each needs real source material and human-reviewed references before reporting quality results.
