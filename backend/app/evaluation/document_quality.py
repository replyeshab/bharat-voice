"""Human-grounded OCR, formula, matrix and layout metrics.

This module scores predictions against reviewed reference annotations. It never
creates labels or infers ground truth from agreement between OCR providers.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


def edit_distance(reference: str, prediction: str) -> int:
    """Levenshtein distance with O(min(n, m)) memory."""
    if len(reference) < len(prediction):
        reference, prediction = prediction, reference
    previous = list(range(len(prediction) + 1))
    for row_index, ref_char in enumerate(reference, 1):
        current = [row_index]
        for col_index, pred_char in enumerate(prediction, 1):
            current.append(min(
                current[-1] + 1,
                previous[col_index] + 1,
                previous[col_index - 1] + (ref_char != pred_char),
            ))
        previous = current
    return previous[-1]


def character_error_rate(reference: str, prediction: str) -> float:
    reference = reference or ""
    prediction = prediction or ""
    return edit_distance(reference, prediction) / max(1, len(reference))


def word_error_rate(reference: str, prediction: str) -> float:
    ref_words = (reference or "").split()
    pred_words = (prediction or "").split()
    return edit_distance_words(ref_words, pred_words) / max(1, len(ref_words))


def edit_distance_words(reference: list[str], prediction: list[str]) -> int:
    if len(reference) < len(prediction):
        reference, prediction = prediction, reference
    previous = list(range(len(prediction) + 1))
    for row_index, ref_word in enumerate(reference, 1):
        current = [row_index]
        for col_index, pred_word in enumerate(prediction, 1):
            current.append(min(
                current[-1] + 1,
                previous[col_index] + 1,
                previous[col_index - 1] + (ref_word != pred_word),
            ))
        previous = current
    return previous[-1]


def normalize_latex_whitespace(value: str) -> str:
    """Normalize only wrapper delimiters and whitespace; preserve all math symbols."""
    text = (value or "").strip()
    wrappers = ((r"\(", r"\)"), (r"\[", r"\]"), ("$$", "$$"), ("$", "$"))
    for left, right in wrappers:
        if text.startswith(left) and text.endswith(right) and len(text) >= len(left) + len(right):
            text = text[len(left):-len(right)]
            break
    return re.sub(r"\s+", "", text)


def formula_exact_match(reference: str, prediction: str) -> bool:
    return normalize_latex_whitespace(reference) == normalize_latex_whitespace(prediction)


def normalized_formula_edit_distance(reference: str, prediction: str) -> float:
    ref = normalize_latex_whitespace(reference)
    pred = normalize_latex_whitespace(prediction)
    if not ref and not pred:
        return 0.0
    return edit_distance(ref, pred) / max(1, len(ref))


def matrix_metrics(reference: list[list[Any]], prediction: list[list[Any]]) -> dict[str, Any]:
    ref_rows = len(reference)
    ref_columns = max((len(row) for row in reference), default=0)
    pred_rows = len(prediction)
    pred_columns = max((len(row) for row in prediction), default=0)
    dimensions_match = (
        ref_rows == pred_rows
        and ref_columns == pred_columns
        and all(len(row) == ref_columns for row in reference)
        and all(len(row) == pred_columns for row in prediction)
    )
    total = sum(len(row) for row in reference)
    matched = 0
    for row_index, row in enumerate(reference):
        for col_index, value in enumerate(row):
            if row_index < pred_rows and col_index < len(prediction[row_index]):
                matched += prediction[row_index][col_index] == value
    return {
        "dimensions_match": dimensions_match,
        "reference_dimensions": [ref_rows, ref_columns],
        "predicted_dimensions": [pred_rows, pred_columns],
        "entry_accuracy": matched / max(1, total),
        "entry_count": total,
        "exact_matrix_match": dimensions_match and matched == total,
    }


def box_iou(left: list[float], right: list[float]) -> float:
    if len(left) != 4 or len(right) != 4:
        raise ValueError("Bounding boxes must contain x1, y1, x2, y2")
    lx1, ly1, lx2, ly2 = left
    rx1, ry1, rx2, ry2 = right
    if lx2 <= lx1 or ly2 <= ly1 or rx2 <= rx1 or ry2 <= ry1:
        raise ValueError("Bounding boxes must have positive width and height")
    intersection_width = max(0.0, min(lx2, rx2) - max(lx1, rx1))
    intersection_height = max(0.0, min(ly2, ry2) - max(ly1, ry1))
    intersection = intersection_width * intersection_height
    left_area = (lx2 - lx1) * (ly2 - ly1)
    right_area = (rx2 - rx1) * (ry2 - ry1)
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def region_detection_metrics(
    reference: list[dict[str, Any]],
    prediction: list[dict[str, Any]],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, float | int]:
    """Greedy class-aware matching; each reviewed/predicted region is matched once."""
    if not 0 < iou_threshold <= 1:
        raise ValueError("IoU threshold must be in (0, 1]")
    candidates: list[tuple[float, int, int]] = []
    for pred_index, pred in enumerate(prediction):
        for ref_index, ref in enumerate(reference):
            if str(pred.get("kind", "")).lower() != str(ref.get("kind", "")).lower():
                continue
            score = box_iou(pred["bbox"], ref["bbox"])
            if score >= iou_threshold:
                candidates.append((score, pred_index, ref_index))
    candidates.sort(reverse=True)
    used_prediction: set[int] = set()
    used_reference: set[int] = set()
    for _, pred_index, ref_index in candidates:
        if pred_index not in used_prediction and ref_index not in used_reference:
            used_prediction.add(pred_index)
            used_reference.add(ref_index)
    true_positive = len(used_prediction)
    precision = true_positive / len(prediction) if prediction else (1.0 if not reference else 0.0)
    recall = true_positive / len(reference) if reference else (1.0 if not prediction else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": true_positive,
        "false_positive": len(prediction) - true_positive,
        "false_negative": len(reference) - true_positive,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _exact_multiset_counts(
    references: list[Any],
    predictions: list[Any],
    normalizer,
) -> tuple[int, int, int]:
    """One-to-one exact matching; extra predictions count as false positives."""
    from collections import Counter

    normalized_references = [
        normalizer(value) for value in references
        if normalizer(value)
    ]
    normalized_predictions = [
        normalizer(value) for value in predictions
        if normalizer(value)
    ]
    overlap = Counter(normalized_references) & Counter(normalized_predictions)
    true_positive = sum(overlap.values())
    false_positive = len(normalized_predictions) - true_positive
    false_negative = len(normalized_references) - true_positive
    return true_positive, false_positive, false_negative


def _precision_recall_f1(
    true_positive: int,
    false_positive: int,
    false_negative: int,
) -> dict[str, float | int | None]:
    predicted_count = true_positive + false_positive
    reference_count = true_positive + false_negative
    if predicted_count == 0 and reference_count == 0:
        precision = recall = f1 = None
    else:
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / reference_count if reference_count else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0.0
        )
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "reference_count": reference_count,
        "prediction_count": predicted_count,
        "precision": round(precision, 6) if precision is not None else None,
        "recall": round(recall, 6) if recall is not None else None,
        "f1": round(f1, 6) if f1 is not None else None,
    }


def evaluate_document_quality(rows: list[dict[str, Any]], *, iou_threshold: float = 0.5) -> dict[str, Any]:
    if not rows:
        raise ValueError("Document-quality dataset contains no reviewed cases")
    per_language: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        language = str(row.get("language") or "unspecified").lower()
        if not isinstance(row.get("reference_text"), str) or not isinstance(row.get("predicted_text"), str):
            raise ValueError("Each row needs reference_text and predicted_text strings")
        text_result = {
            "cer": character_error_rate(row["reference_text"], row["predicted_text"]),
            "wer": word_error_rate(row["reference_text"], row["predicted_text"]),
        }
        refs = row.get("reference_formulas", [])
        preds = row.get("predicted_formulas", [])
        if not isinstance(refs, list) or not isinstance(preds, list):
            raise ValueError("Formula annotations must be arrays")
        formula_results = []
        for index, expected in enumerate(refs):
            actual = preds[index] if index < len(preds) else ""
            formula_results.append({
                "exact_match": formula_exact_match(str(expected), str(actual)),
                "normalized_edit_distance": normalized_formula_edit_distance(str(expected), str(actual)),
            })
        formula_counts = _exact_multiset_counts(
            refs, preds, lambda value: normalize_latex_whitespace(str(value))
        )

        reference_matrices = row.get("reference_matrices", [])
        predicted_matrices = row.get("predicted_matrices", [])
        if not isinstance(reference_matrices, list) or not isinstance(predicted_matrices, list):
            raise ValueError("Matrix annotations must be arrays")
        matrices = []
        for index, expected in enumerate(reference_matrices):
            actual_matrix = predicted_matrices[index] if index < len(predicted_matrices) else []
            matrices.append(matrix_metrics(expected, actual_matrix))
        matrix_counts = _exact_multiset_counts(
            reference_matrices,
            predicted_matrices,
            lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        )
        regions = None
        if "reference_regions" in row or "predicted_regions" in row:
            regions = region_detection_metrics(
                row.get("reference_regions", []),
                row.get("predicted_regions", []),
                iou_threshold=iou_threshold,
            )
        per_language[language].append({
            **text_result,
            "formula_results": formula_results,
            "formula_counts": formula_counts,
            "formula_reference_count": len(refs),
            "formula_prediction_count": len(preds),
            "matrix_results": matrices,
            "matrix_counts": matrix_counts,
            "matrix_reference_count": len(reference_matrices),
            "matrix_prediction_count": len(predicted_matrices),
            "region_results": regions,
        })

    language_report: dict[str, Any] = {}
    for language, cases in sorted(per_language.items()):
        formula_rows = [item for case in cases for item in case["formula_results"]]
        matrix_rows = [item for case in cases for item in case["matrix_results"]]
        region_rows = [case["region_results"] for case in cases if case["region_results"] is not None]
        formula_counts = _precision_recall_f1(
            sum(item["formula_counts"][0] for item in cases),
            sum(item["formula_counts"][1] for item in cases),
            sum(item["formula_counts"][2] for item in cases),
        )
        matrix_counts = _precision_recall_f1(
            sum(item["matrix_counts"][0] for item in cases),
            sum(item["matrix_counts"][1] for item in cases),
            sum(item["matrix_counts"][2] for item in cases),
        )
        language_report[language] = {
            "case_count": len(cases),
            "mean_cer": round(mean(item["cer"] for item in cases), 6),
            "mean_wer": round(mean(item["wer"] for item in cases), 6),
            "formula_count": len(formula_rows),
            "formula_exact_match_rate": round(
                mean(item["exact_match"] for item in formula_rows), 6
            ) if formula_rows else None,
            "formula_normalized_edit_distance": round(
                mean(item["normalized_edit_distance"] for item in formula_rows), 6
            ) if formula_rows else None,
            "formula_detection": formula_counts,
            "matrix_count": len(matrix_rows),
            "matrix_dimension_accuracy": round(
                mean(item["dimensions_match"] for item in matrix_rows), 6
            ) if matrix_rows else None,
            "matrix_entry_accuracy": round(
                mean(item["entry_accuracy"] for item in matrix_rows), 6
            ) if matrix_rows else None,
            "matrix_detection": matrix_counts,
            "region_detection": {
                key: sum(int(item[key]) for item in region_rows)
                if key in {"true_positive", "false_positive", "false_negative"}
                else round(mean(float(item[key]) for item in region_rows), 6)
                for key in ("true_positive", "false_positive", "false_negative", "precision", "recall", "f1")
            } if region_rows else None,
        }
    return {
        "case_count": len(rows),
        "iou_threshold": iou_threshold,
        "normalization": "formula wrapper delimiters and whitespace only; math symbols/order preserved",
        "per_language": language_report,
    }


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise ValueError("row must be a JSON object")
                rows.append(item)
            except Exception as exc:
                raise ValueError(f"Invalid document-quality row {line_number}: {exc}") from exc
    if not rows:
        raise ValueError("Document-quality dataset contains no rows")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Score reviewed OCR/math/layout predictions.")
    parser.add_argument("--dataset", required=True, help="Human-reviewed JSONL dataset")
    parser.add_argument("--output", default="document-quality-report.json")
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    args = parser.parse_args()
    report = evaluate_document_quality(load_jsonl(args.dataset), iou_threshold=args.iou_threshold)
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"case_count": report["case_count"], "output": args.output,
                      "per_language": report["per_language"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
