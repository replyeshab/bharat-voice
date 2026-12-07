"""Extended, reproducible RAG evaluation reports.

Consumes the existing JSONL retrieval traces. It does not call an LLM or fabricate
human labels: answer-quality fields are included only when supplied by reviewers.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean
from typing import Any

from .metrics import evaluate_case


METRICS = ("precision_at_k", "recall_at_k", "mrr_at_k", "ndcg_at_k")


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return round(ordered[lower] * (1 - fraction) + ordered[upper] * fraction, 3)


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    cases = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                if not isinstance(case, dict):
                    raise ValueError("each JSONL row must be an object")
                if not isinstance(case.get("relevant_chunk_ids"), list):
                    raise ValueError("relevant_chunk_ids must be an array")
                if not isinstance(case.get("retrieved_chunk_ids"), list):
                    raise ValueError("retrieved_chunk_ids must be an array")
                if case.get("latency_ms") is not None and float(case["latency_ms"]) < 0:
                    raise ValueError("latency_ms cannot be negative")
                cases.append(case)
            except Exception as exc:
                raise ValueError(f"Invalid benchmark row {line_number}: {exc}") from exc
    if not cases:
        raise ValueError("Benchmark dataset contains no cases")
    return cases


def _summarize(cases: list[dict[str, Any]], k: int) -> dict[str, Any]:
    rows = [evaluate_case(case, k) for case in cases]
    result: dict[str, Any] = {
        "case_count": len(rows),
        "k": k,
        "metrics": {metric: round(mean(row[metric] for row in rows), 6) for metric in METRICS},
    }
    latencies = [float(row["latency_ms"]) for row in rows if row.get("latency_ms") is not None]
    result["latency_ms"] = {
        "measured_cases": len(latencies),
        "mean": round(mean(latencies), 3) if latencies else None,
        "p50": _percentile(latencies, 0.50),
        "p95": _percentile(latencies, 0.95),
    }
    # Human review is optional; missing labels are never treated as negative or positive.
    review_fields = {
        "faithful": "faithfulness_rate",
        "answer_relevant": "answer_relevance_rate",
        "citation_supported": "citation_support_rate",
    }
    result["human_review"] = {}
    for field, output in review_fields.items():
        labels = []
        for case in cases:
            review = case.get("human_review")
            if isinstance(review, dict) and isinstance(review.get(field), bool):
                labels.append(review[field])
        result["human_review"][output] = round(mean(labels), 6) if labels else None
        result["human_review"][output + "_reviewed_count"] = len(labels)

    for dimension in ("language", "document_id"):
        groups: dict[str, list[dict[str, Any]]] = {}
        for case in cases:
            key = case.get(dimension) or "unspecified"
            groups.setdefault(str(key), []).append(case)
        result["by_" + dimension] = {
            key: {
                "case_count": len(group),
                "metrics": {
                    metric: round(mean(evaluate_case(item, k)[metric] for item in group), 6)
                    for metric in METRICS
                },
            }
            for key, group in sorted(groups.items())
        }
    return result


def evaluate_file(path: str | Path, k: int = 5) -> dict[str, Any]:
    if k <= 0:
        raise ValueError("k must be positive")
    return _summarize(load_cases(path), k)


def compare_files(runs: dict[str, str | Path], k: int = 5) -> dict[str, Any]:
    if not runs:
        raise ValueError("Provide at least one named run")
    return {
        "k": k,
        "runs": {name: evaluate_file(path, k) for name, path in sorted(runs.items())},
        "comparison_note": (
            "Compare runs only when they use the same held-out questions, relevance labels, "
            "document corpus and chunk-ID policy. Latency requires the same hardware and conditions."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare named RAG retrieval JSONL benchmark runs.")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--run", action="append", required=True, metavar="NAME=PATH",
                        help="Repeat for each configuration, e.g. dense=results/dense.jsonl")
    parser.add_argument("--output", help="Optional path for the JSON report")
    args = parser.parse_args()
    runs = {}
    for item in args.run:
        if "=" not in item:
            parser.error("--run must use NAME=PATH")
        name, path = item.split("=", 1)
        if not name or not path or name in runs:
            parser.error("run names and paths must be non-empty; names must be unique")
        runs[name] = path
    report = compare_files(runs, args.k)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
