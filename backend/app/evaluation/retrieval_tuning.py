"""One-factor-at-a-time retrieval parameter evaluation on a human-labelled JSONL set.

Dataset row schema:
{
  "query": "question in the learner's language",
  "documents": [
    {"document_id": "doc-a", "document_name": "notes.pdf", "text": "--- Page 1 ---\\n..."}
  ],
  "relevant_chunk_ids": ["doc-a:p1:c1"]
}

Relevant IDs must be reviewed by a human and use the same stable IDs emitted by
EvidenceChunk.chunk_id. This module does not fabricate relevance labels.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from app.evaluation.metrics import mrr_at_k, ndcg_at_k, precision_at_k, recall_at_k
from app.services.learning_retrieval import (
    EvidenceDocument,
    RetrievalParameters,
    retrieve_evidence_across_documents,
)

DEFAULT_PARAMETER_SWEEP: dict[str, list[Any]] = {
    "bm25_k1": [1.2, 1.5, 1.8],
    "bm25_b": [0.5, 0.75, 0.9],
    "bridge_term_weight": [0.0, 0.65, 1.0],
    "bridge_term_limit": [4, 8, 12],
    "rrf_constant": [20, 60, 100],
    "lexical_weight": [0.35, 0.55, 0.7],
    "dense_weight": [0.3, 0.45, 0.65],
    "reranker_weight": [0.2, 0.35, 0.5],
    "candidate_multiplier": [2, 4, 6],
}


def load_jsonl_dataset(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                if not isinstance(case, dict) or not isinstance(case.get("query"), str):
                    raise ValueError("query must be a string")
                if not isinstance(case.get("documents"), list) or not case["documents"]:
                    raise ValueError("documents must be a non-empty array")
                if not isinstance(case.get("relevant_chunk_ids"), list):
                    raise ValueError("relevant_chunk_ids must be an array")
                if not case["relevant_chunk_ids"]:
                    raise ValueError("relevant_chunk_ids must contain at least one reviewed ID")
                for document in case["documents"]:
                    if not isinstance(document, dict) or not isinstance(document.get("text"), str):
                        raise ValueError("each document must include text")
                    if not document.get("document_id") and not document.get("document_name"):
                        raise ValueError("each document needs document_id or document_name")
                rows.append(case)
            except Exception as exc:
                raise ValueError(f"Invalid retrieval dataset row {line_number}: {exc}") from exc
    if not rows:
        raise ValueError("Retrieval dataset contains no cases")
    return rows


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return round(ordered[lower], 3)
    return round(
        ordered[lower] * (upper - position) + ordered[upper] * (position - lower),
        3,
    )


def evaluate_retrieval_parameters(
    cases: list[dict[str, Any]],
    *,
    base_parameters: RetrievalParameters | None = None,
    parameter_values: dict[str, list[Any]] | None = None,
    k: int = 5,
) -> dict[str, Any]:
    """Evaluate baseline and each supplied parameter value independently.

    One-factor-at-a-time results are diagnostic, not a global optimizer: tune on a
    training split, select a configuration, then report once on a held-out test split.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    base = base_parameters or RetrievalParameters.from_settings()
    sweep = parameter_values or DEFAULT_PARAMETER_SWEEP
    allowed = set(RetrievalParameters.__dataclass_fields__)
    unknown = set(sweep) - allowed
    if unknown:
        raise ValueError(f"Unknown retrieval parameters: {', '.join(sorted(unknown))}")

    trials: list[dict[str, Any]] = []

    def run_trial(label: str, parameters: RetrievalParameters) -> dict[str, Any]:
        metric_rows: list[dict[str, float]] = []
        latencies: list[float] = []
        methods: dict[str, int] = {}
        for case in cases:
            documents = [
                EvidenceDocument(
                    document_id=str(document.get("document_id") or ""),
                    document_name=str(document.get("document_name") or ""),
                    text=document["text"],
                )
                for document in case["documents"]
            ]
            started = time.perf_counter()
            evidence = retrieve_evidence_across_documents(
                documents,
                case["query"],
                limit=k,
                parameters=parameters,
            )
            latencies.append((time.perf_counter() - started) * 1000)
            retrieved_ids = [item.chunk_id for item in evidence if item.chunk_id]
            relevant = set(case["relevant_chunk_ids"])
            metric_rows.append({
                "precision_at_k": precision_at_k(retrieved_ids, relevant, k),
                "recall_at_k": recall_at_k(retrieved_ids, relevant, k),
                "mrr_at_k": mrr_at_k(retrieved_ids, relevant, k),
                "ndcg_at_k": ndcg_at_k(retrieved_ids, relevant, k),
            })
            for item in evidence:
                methods[item.retrieval_method] = methods.get(item.retrieval_method, 0) + 1

        summary = {
            metric: round(statistics.mean(row[metric] for row in metric_rows), 6)
            for metric in ("precision_at_k", "recall_at_k", "mrr_at_k", "ndcg_at_k")
        }
        summary.update({
            "mean_latency_ms": round(statistics.mean(latencies), 3),
            "p50_latency_ms": _percentile(latencies, 0.50),
            "p95_latency_ms": _percentile(latencies, 0.95),
        })
        return {
            "trial": label,
            "metrics": summary,
            "retrieval_methods": methods,
            "case_count": len(cases),
        }

    trials.append(run_trial("baseline", base))
    for parameter_name, values in sweep.items():
        if parameter_name in {"dense_weight", "lexical_weight", "rrf_constant"} and not base.dense_enabled:
            # These settings only affect reciprocal-rank fusion when dense retrieval is active.
            continue
        if parameter_name == "reranker_weight" and not base.reranker_enabled:
            continue
        for value in values:
            candidate = replace(base, **{parameter_name: value})
            result = run_trial(f"{parameter_name}={value}", candidate)
            result["parameter"] = parameter_name
            result["value"] = value
            result["parameters"] = asdict(candidate)
            trials.append(result)

    return {
        "k": k,
        "case_count": len(cases),
        "baseline_parameters": asdict(base),
        "evaluation_protocol": "one-factor-at-a-time; select on train/dev, report once on held-out test",
        "trials": trials,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate BharatVoice retrieval ranking parameters.")
    parser.add_argument("--dataset", required=True, help="Human-labelled retrieval JSONL dataset")
    parser.add_argument("--output", default="retrieval-parameter-report.json", help="Output JSON report")
    parser.add_argument("--k", type=int, default=5, help="Ranking cutoff")
    args = parser.parse_args()

    cases = load_jsonl_dataset(args.dataset)
    report = evaluate_retrieval_parameters(cases, k=args.k)
    output = Path(args.output)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "case_count": report["case_count"],
        "trials": len(report["trials"]),
        "output": str(output),
        "baseline": report["trials"][0]["metrics"],
    }, indent=2))


if __name__ == "__main__":
    main()
