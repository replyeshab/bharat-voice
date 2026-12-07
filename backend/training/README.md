# BharatVoice multilingual embedding fine-tuning

This is an explicit offline training workflow. It does not train during API startup, and
no model weights are committed.

## Install optional training dependencies

From `backend/`:

```bash
pip install -r requirements-training.txt
```

## Export document chunks

Create `chunks.jsonl`, one record per chunk:

```json
{"source_id":"bn-report-01","chunk_id":"page-2-block-4","language":"bn","text":"..."}
```

Use stable source IDs. Include examples from each language and document type you intend
to support. Keep all chunks from one source document together when splitting data.

## Build candidate question/passage pairs

```bash
export GROQ_API_KEY="..."
python training/build_pairs.py --input chunks.jsonl --output candidate_pairs.jsonl
```

The generator requests questions in the passage language. This is weak supervision:
review questions for correctness, natural phrasing, answerability, script integrity and
language identification. Remove duplicates and unsupported questions. Do not send private
or sensitive documents to an external model without permission.

## Fine-tune

```bash
python training/train_embeddings.py --data reviewed_pairs.jsonl --epochs 1
```

Default model: `intfloat/multilingual-e5-base`. The script applies E5's required query
and passage prefixes and trains with in-batch negatives. It reserves source documents
for validation rather than splitting near-duplicate chunks randomly.

## Evaluation and rollout

Run the existing RAG evaluation harness per language on a manually labelled held-out set.
Compare base and fine-tuned Recall@k, MRR@k, NDCG@k, latency and memory. OCR, translation
and speech require separate datasets and task-specific evaluation; this embedding fine-tune
does not train those components. Re-embed the vector index before using the new encoder,
and keep the original model as a rollback option.

No training run, model artifact, or improvement claim is implied by committing these scripts.
