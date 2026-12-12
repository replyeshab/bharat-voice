"""Score local DOCX/PPTX extraction against human-checked text references."""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from app.evaluation.document_quality import character_error_rate, word_error_rate
from app.services.office_documents import extract_office_document_text


def evaluate_office_documents(rows: list[dict[str, Any]], *, root: str | Path = ".") -> dict[str, Any]:
    if not rows:
        raise ValueError("Office evaluation dataset contains no rows")
    root_path = Path(root).resolve()
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        filename = str(row.get("filename") or "")
        if Path(filename).suffix.lower() not in {".docx", ".pptx"}:
            raise ValueError("Office evaluation only accepts .docx and .pptx filenames")
        candidate_path = (root_path / str(row.get("path") or "")).resolve()
        if root_path not in candidate_path.parents or not candidate_path.is_file():
            raise ValueError("Each Office sample path must resolve to a file under the dataset root")
        reference = row.get("reference_text")
        if not isinstance(reference, str):
            raise ValueError("Each Office sample needs manually reviewed reference_text")
        extracted = extract_office_document_text(filename, candidate_path.read_bytes())
        page_marker_count = extracted.count("--- Page ")
        # Exclude the parser's explanatory pagination disclaimer from text accuracy.
        extracted = extracted.replace(
            "\n\n[DOCX note: page numbers are flow-layout dependent and are not exact page citations.]",
            "",
        )
        extracted = "\\n".join(
            line for line in extracted.splitlines()
            if not line.strip().startswith("--- Page ")
        )
        kind = Path(filename).suffix.lower()[1:]
        groups[kind].append({
            "cer": character_error_rate(reference, extracted),
            "wer": word_error_rate(reference, extracted),
            "reference_characters": len(reference),
            "extracted_characters": len(extracted),
            "slide_or_page_markers": page_marker_count,
        })
    return {
        "document_count": len(rows),
        "by_format": {
            kind: {
                "document_count": len(items),
                "mean_cer": round(mean(item["cer"] for item in items), 6),
                "mean_wer": round(mean(item["wer"] for item in items), 6),
                "mean_reference_characters": round(mean(item["reference_characters"] for item in items), 2),
                "mean_extracted_characters": round(mean(item["extracted_characters"] for item in items), 2),
                "mean_page_or_slide_markers": round(mean(item["slide_or_page_markers"] for item in items), 2),
            }
            for kind, items in sorted(groups.items())
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate native DOCX/PPTX text extraction.")
    parser.add_argument("--dataset", required=True, help="Human-reviewed JSONL with relative source paths")
    parser.add_argument("--root", default=".", help="Root directory containing consented Office samples")
    parser.add_argument("--output", default="office-extraction-report.json")
    args = parser.parse_args()
    rows = []
    with Path(args.dataset).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at line {line_number}") from exc
    report = evaluate_office_documents(rows, root=args.root)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"document_count": report["document_count"], "output": args.output,
                      "by_format": report["by_format"]}, indent=2))


if __name__ == "__main__":
    main()
