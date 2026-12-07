## Extended reporting and retrieval comparisons

For per-language/per-document slices, latency p50/p95, explicit human-review sample
counts, and side-by-side named retrieval configurations, run from `backend/`:

```bash
python -m app.evaluation.reporting --k 5 \
  --run bm25=results/bm25.jsonl \
  --run bm25-expanded=results/bm25-expanded.jsonl \
  --output results/retrieval-comparison.json
```

All runs must use identical held-out questions, gold passage labels, source documents and
chunk-ID policy. Human-review labels remain optional and are counted only when a reviewer
has supplied a boolean. This report does not execute OCR, the live retriever, or the LLM;
export ranked passage IDs and measured retrieval latency from each configuration first.
OCR CER/WER, translation, speech and summary factuality require separate ground-truth
benchmarks and must not be inferred from these RAG scores.
