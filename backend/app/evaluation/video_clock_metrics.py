"""Metrics for comparing sampled player-clock estimates with manually logged video time."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def evaluate_video_clock(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate start/end player-time error and timestamp coverage per scenario."""
    if not rows:
        raise ValueError("Video-clock dataset contains no cases")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        scenario = str(row.get("scenario") or "unspecified")
        expected_start = row.get("expected_video_start_s")
        expected_end = row.get("expected_video_end_s")
        predicted_start = row.get("predicted_video_start_s")
        predicted_end = row.get("predicted_video_end_s")
        expected_valid = all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
            for v in (expected_start, expected_end)
        ) and expected_end >= expected_start
        if not expected_valid:
            raise ValueError("Each row needs valid, ordered expected video start/end values")
        predicted_valid = all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
            for v in (predicted_start, predicted_end)
        ) and predicted_end >= predicted_start
        groups[scenario].append({
            "covered": predicted_valid,
            "start_error_s": abs(predicted_start - expected_start) if predicted_valid else None,
            "end_error_s": abs(predicted_end - expected_end) if predicted_valid else None,
            "signed_start_error_s": predicted_start - expected_start if predicted_valid else None,
            "signed_end_error_s": predicted_end - expected_end if predicted_valid else None,
        })

    report = {}
    for scenario, cases in sorted(groups.items()):
        covered = [case for case in cases if case["covered"]]
        start_errors = [case["start_error_s"] for case in covered]
        end_errors = [case["end_error_s"] for case in covered]
        all_errors = start_errors + end_errors
        report[scenario] = {
            "case_count": len(cases),
            "covered_count": len(covered),
            "coverage": round(len(covered) / len(cases), 6),
            "mean_absolute_error_s": round(mean(all_errors), 6) if all_errors else None,
            "p50_absolute_error_s": round(_percentile(all_errors, 0.5), 6) if all_errors else None,
            "p95_absolute_error_s": round(_percentile(all_errors, 0.95), 6) if all_errors else None,
            "mean_signed_start_error_s": round(mean(case["signed_start_error_s"] for case in covered), 6) if covered else None,
            "mean_signed_end_error_s": round(mean(case["signed_end_error_s"] for case in covered), 6) if covered else None,
        }
    return {"case_count": len(rows), "by_scenario": report}


def main() -> None:
    parser = argparse.ArgumentParser(description="Score reviewed video-clock estimate timing.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--output", default="video-clock-report.json")
    args = parser.parse_args()
    rows = []
    with Path(args.dataset).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at line {line_number}") from exc
    report = evaluate_video_clock(rows)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"case_count": report["case_count"], "output": args.output,
                      "by_scenario": report["by_scenario"]}, indent=2))


if __name__ == "__main__":
    main()
