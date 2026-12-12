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
    "dense_min_similarity": [0.05, 0.15, 0.3],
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
    include_optional_model_paths: bool = False,
) -> dict[str, Any]:
    """Evaluate baseline and each supplied parameter value independently.

    One-factor-at-a-time results are diagnostic, not a global optimizer: tune on a
    training split, select a configuration, then report once on a held-out test split.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    base = base_parameters or RetrievalParameters.from_settings()
    sweep = parameter_values if parameter_values is not None else dict(DEFAULT_PARAMETER_SWEEP)
    if include_optional_model_paths:
        sweep = {
            **sweep,
            "dense_enabled": [False, True],
            "reranker_enabled": [False, True],
        }
    allowed = set(RetrievalParameters.__dataclass_fields__)
    unknown = set(sweep) - allowed
    if unknown:
        raise ValueError(f"Unknown retrieval parameters: {', '.join(sorted(unknown))}")

    trials: list[dict[str, Any]] = []

    def run_trial(label: str, parameters: RetrievalParameters) -> dict[str, Any]:
        metric_rows: list[dict[str, Any]] = []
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
                "language": str(case.get("language") or "unspecified").lower(),
                "precision_at_k": precision_at_k(retrieved_ids, relevant, k),
                "recall_at_k": recall_at_k(retrieved_ids, relevant, k),
                "mrr_at_k": mrr_at_k(retrieved_ids, relevant, k),
                "ndcg_at_k": ndcg_at_k(retrieved_ids, relevant, k),
            })
            for item in evidence:
                methods[item.retrieval_method] = methods.get(item.retrieval_method, 0) + 1

        metric_names = ("precision_at_k", "recall_at_k", "mrr_at_k", "ndcg_at_k")
        summary = {
            metric: round(statistics.mean(row[metric] for row in metric_rows), 6)
            for metric in metric_names
        }
        language_groups: dict[str, list[dict[str, Any]]] = {}
        for row in metric_rows:
            language_groups.setdefault(row["language"], []).append(row)
        per_language = {
            language: {
                "case_count": len(rows),
                **{
                    metric: round(statistics.mean(row[metric] for row in rows), 6)
                    for metric in metric_names
                },
            }
            for language, rows in sorted(language_groups.items())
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
            "per_language": per_language,
        }

    trials.append(run_trial("baseline", base))
    if include_optional_model_paths:
        optional_combo = replace(base, dense_enabled=True, reranker_enabled=True)
        trials.append(run_trial("dense_and_reranker_enabled", optional_combo))
    for parameter_name, values in sweep.items():
        dense_parameters = {
            "dense_weight", "lexical_weight", "rrf_constant", "dense_min_similarity",
        }
        if parameter_name in dense_parameters and not (base.dense_enabled or include_optional_model_paths):
            # Avoid model downloads unless the caller explicitly opts into the optional path.
            continue
        if parameter_name == "reranker_weight" and not (base.reranker_enabled or include_optional_model_paths):
            continue
        for value in values:
            candidate_base = base
            if include_optional_model_paths and parameter_name in dense_parameters:
                candidate_base = replace(candidate_base, dense_enabled=True, reranker_enabled=True)
            if include_optional_model_paths and parameter_name == "reranker_weight":
                candidate_base = replace(candidate_base, dense_enabled=True, reranker_enabled=True)
            candidate = replace(candidate_base, **{parameter_name: value})
            result = run_trial(f"{parameter_name}={value}", candidate)
            result["parameter"] = parameter_name
            result["value"] = value
            result["parameters"] = asdict(candidate)
            trials.append(result)

    return {
        "k": k,
        "case_count": len(cases),
        "baseline_parameters": asdict(base),
        "optional_model_paths_included": include_optional_model_paths,
        "languages": sorted({str(case.get("language") or "unspecified").lower() for case in cases}),
        "evaluation_protocol": "one-factor-at-a-time; tune on train/dev and report once on a source-disjoint held-out test set",
        "trials": trials,
    }


def select_dataset_split(
    cases: list[dict[str, Any]],
    split: str = "all",
) -> list[dict[str, Any]]:
    if split not in {"train", "dev", "test", "all"}:
        raise ValueError("split must be train, dev, test or all")
    labelled = any("split" in case for case in cases)
    if split == "all":
        if labelled:
            return [case for case in cases if case.get("split") in {"train", "dev", "test"}]
        return cases
    if not labelled:
        raise ValueError("Dataset rows do not define a split; add train/dev/test labels or use --split all")
    selected = [case for case in cases if case.get("split") == split]
    if not selected:
        raise ValueError(f"Dataset contains no rows for split '{split}'")
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate BharatVoice retrieval ranking parameters.")
    parser.add_argument("--dataset", required=True, help="Human-labelled retrieval JSONL dataset")
    parser.add_argument("--output", default="retrieval-parameter-report.json", help="Output JSON report")
    parser.add_argument("--k", type=int, default=5, help="Ranking cutoff")
    parser.add_argument("--split", choices=("train", "dev", "test", "all"), default="all")
    parser.add_argument(
        "--include-optional-model-paths",
        action="store_true",
        help="Explicitly evaluate dense embeddings and cross-encoder reranking; may download model weights",
    )
    args = parser.parse_args()

    cases = select_dataset_split(load_jsonl_dataset(args.dataset), args.split)
    report = evaluate_retrieval_parameters(
        cases,
        k=args.k,
        include_optional_model_paths=args.include_optional_model_paths,
    )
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
