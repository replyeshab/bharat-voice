# Retrieval ranking and parameter evaluation

BharatVoice retrieval returns a **ranked evidence list**, not an unordered set of chunks.
The first source is the highest-ranked candidate. Each evidence object carries its stable
chunk identifier, final score, ranking method and component scores so the order can be
inspected and reproduced.

## Ranking stages

1. **Page-aware chunking** creates stable IDs such as document-id:p3:c2.
2. **BM25** ranks literal lexical matches. Its k1 controls term-frequency saturation and
   b controls document-length normalization.
3. **Bridge-term expansion** adds a limited number of rare terms from the strongest
   lexical candidates. It supplements the original query; it does not replace it.
4. **Dense retrieval** optionally embeds the query and chunks using a multilingual
   SentenceTransformer. Cosine similarities provide a semantic ranking for passages that
   use different words.
5. **Reciprocal-rank fusion (RRF)** combines lexical and dense ranks without comparing
   raw BM25 and cosine scores as though they were on the same scale.
6. **Cross-encoder reranking** optionally scores the top fused candidates jointly with the
   query and reorders that candidate set.

BM25-only remains the safe default. Dense retrieval and reranking load lazily and fall back
to the lexical baseline if the optional package or model weights are unavailable. Run the
model-backed path in a worker/API host with enough RAM/CPU/GPU; do not enable it on a small
host before measuring cold-start, memory, throughput and cost.

## Parameters and initial defaults

These values are engineering starting points, not tuned optima.

| Parameter | Default | What it controls |
|---|---:|---|
| RETRIEVAL_BM25_K1 | 1.5 | BM25 term-frequency saturation |
| RETRIEVAL_BM25_B | 0.75 | BM25 length normalization |
| RETRIEVAL_BRIDGE_TERM_WEIGHT | 0.65 | Contribution from rare expansion terms |
| RETRIEVAL_BRIDGE_TERM_LIMIT | 8 | Maximum bridge terms |
| RETRIEVAL_RRF_CONSTANT | 60 | Rank-fusion smoothing constant |
| RETRIEVAL_LEXICAL_WEIGHT | 0.55 | Lexical rank contribution when dense is active |
| RETRIEVAL_DENSE_WEIGHT | 0.45 | Dense rank contribution when dense is active |
| RETRIEVAL_DENSE_MIN_SIMILARITY | 0.15 | Minimum cosine score admitted to dense candidates |
| RETRIEVAL_RERANKER_WEIGHT | 0.35 | Cross-encoder contribution to final candidate score |
| RETRIEVAL_CANDIDATE_MULTIPLIER | 4 | Fused candidates sent to reranking relative to requested top-k |

Enable only after installing the optional dependency:

~~~bash
cd backend
pip install -e ".[retrieval]"
~~~

Then configure RETRIEVAL_DENSE_ENABLED=true and/or
RETRIEVAL_RERANKER_ENABLED=true. Model names are configurable through
RETRIEVAL_EMBEDDING_MODEL and RETRIEVAL_RERANKER_MODEL.

## Evaluation protocol

Use a human-reviewed JSONL relevance set. Each row must have:

- query: the learner query in its original language.
- documents: selected document records with stable document_id, optional name and
  exact OCR/transcript text.
- relevant_chunk_ids: one or more reviewed chunk IDs, such as doc-a:p1:c1.

Never infer relevance labels from the model's own results. Keep all pages from one source
document in one data split. Maintain separate train/dev and held-out test sets, with
per-language and per-document-type slices.

Run the one-factor-at-a-time sweep:

~~~bash
cd backend
python -m app.evaluation.retrieval_tuning \
  --dataset path/to/retrieval-ground-truth.jsonl \
  --output results/retrieval-parameter-report.json \
  --k 5
~~~

The evaluator reports **Precision@5, Recall@5, MRR@5, NDCG@5, mean latency, p50 latency
and p95 latency** for the baseline and each effective parameter variant. Dense weights are
skipped when dense retrieval is disabled; reranker weight is skipped when reranking is
disabled. This is an initial sensitivity sweep, not a global optimizer. Tune on train/dev,
select a configuration, and report once on the untouched held-out set.

A model-backed benchmark must also record the model names/versions, whether weights were
already warm, device, batch size, chunk count, language, run date and dependency versions.
Do not promote a new configuration unless it beats the BM25 baseline on the agreed held-out
data without material regressions for any supported language. Do not report benchmark scores
until a labelled dataset has actually been run.

## What is now exposed to the API

Learning Q&A source records expose rank (reference_id), stable chunk_id, final score,
retrieval method, BM25 score, dense similarity and reranker score. Video Q&A exposes the same
ranking diagnostics alongside its captured-audio provenance. Component scores are
diagnostic scores, not probabilities of correctness or entailment.
