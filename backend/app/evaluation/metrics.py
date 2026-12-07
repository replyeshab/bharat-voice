"""Offline retrieval and human-review evaluation helpers for BharatVoice RAG."""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    ranked = retrieved[:k]
    return sum(item in relevant for item in ranked) / k if ranked else 0.0


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    return len(set(retrieved[:k]) & relevant) / len(relevant) if relevant else 0.0


def mrr_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    for rank, chunk_id in enumerate(retrieved[:k], 1):
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    dcg = sum(1 / math.log2(rank + 1) for rank, item in enumerate(retrieved[:k], 1) if item in relevant)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal else 0.0


def evaluate_case(case: dict, k: int = 5) -> dict:
    relevant = set(case.get("relevant_chunk_ids", []))
    retrieved = case.get("retrieved_chunk_ids", [])
    review = case.get("human_review", {})
    if not isinstance(review, dict):
        review = {}
    return {
        "precision_at_k": precision_at_k(retrieved, relevant, k),
        "recall_at_k": recall_at_k(retrieved, relevant, k),
        "mrr_at_k": mrr_at_k(retrieved, relevant, k),
        "ndcg_at_k": ndcg_at_k(retrieved, relevant, k),
        "faithfulness": review.get("faithful"),
        "answer_relevance": review.get("answer_relevant"),
        "citation_supported": review.get("citation_supported"),
        "latency_ms": float(case["latency_ms"]) if case.get("latency_ms") is not None else None,
    }


def evaluate_jsonl(path: str | Path, k: int = 5) -> dict:
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                if not isinstance(case.get("relevant_chunk_ids"), list) or not isinstance(case.get("retrieved_chunk_ids"), list):
                    raise ValueError("relevant_chunk_ids and retrieved_chunk_ids must be arrays")
                review = case.get("human_review", {})
                for field in ("faithful", "answer_relevant", "citation_supported"):
                    if field in review and review[field] not in (True, False, None):
                        raise ValueError(f"human_review.{field} must be true, false, or null")
                rows.append(evaluate_case(case, k))
            except Exception as exc:
                raise ValueError(f"Invalid benchmark row {line_number}: {exc}") from exc
    if not rows:
        raise ValueError("Benchmark dataset contains no cases")
    result = {"case_count": len(rows), "k": k}
    for metric in ("precision_at_k", "recall_at_k", "mrr_at_k", "ndcg_at_k"):
        result[metric] = round(mean(row[metric] for row in rows), 6)
    for field, output in (("faithfulness", "faithfulness_rate"), ("answer_relevance", "answer_relevance_rate"), ("citation_supported", "citation_support_rate")):
        labels = [row[field] for row in rows if row[field] is not None]
        result[output] = round(mean(labels), 6) if labels else None
        result[output + "_reviewed_count"] = len(labels)
    latencies = [row["latency_ms"] for row in rows if row["latency_ms"] is not None]
    result["mean_latency_ms"] = round(mean(latencies), 3) if latencies else None
    return result
