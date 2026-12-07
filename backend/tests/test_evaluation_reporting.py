import json
import tempfile
import unittest
from pathlib import Path

from app.evaluation.reporting import compare_files, evaluate_file


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "run.jsonl"
        cases = [
            {"case_id": "a", "language": "bn", "document_id": "paper-1",
             "relevant_chunk_ids": ["c1"], "retrieved_chunk_ids": ["c1", "c2"],
             "latency_ms": 10, "human_review": {"faithful": True}},
            {"case_id": "b", "language": "hi", "document_id": "paper-2",
             "relevant_chunk_ids": ["c3"], "retrieved_chunk_ids": ["c4", "c3"],
             "latency_ms": 30, "human_review": {"faithful": False}},
        ]
        self.path.write_text("\n".join(json.dumps(x) for x in cases) + "\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_reports_latency_slices_and_review_counts(self):
        report = evaluate_file(self.path, k=2)
        self.assertEqual(report["case_count"], 2)
        self.assertEqual(report["latency_ms"]["p50"], 20.0)
        self.assertEqual(report["latency_ms"]["p95"], 29.0)
        self.assertEqual(report["by_language"]["bn"]["case_count"], 1)
        self.assertEqual(report["human_review"]["faithfulness_rate"], 0.5)
        self.assertEqual(report["human_review"]["faithfulness_rate_reviewed_count"], 2)

    def test_comparison_keeps_runs_separate(self):
        report = compare_files({"hybrid": self.path, "dense": self.path}, k=2)
        self.assertEqual(set(report["runs"]), {"dense", "hybrid"})

    def test_missing_or_malformed_review_data_is_not_counted(self):
        cases = [
            {"relevant_chunk_ids": ["c1"], "retrieved_chunk_ids": ["c1"], "human_review": "invalid"},
            {"relevant_chunk_ids": ["c2"], "retrieved_chunk_ids": ["c2"]},
        ]
        self.path.write_text("\n".join(json.dumps(x) for x in cases) + "\n", encoding="utf-8")
        report = evaluate_file(self.path, k=1)
        self.assertIsNone(report["human_review"]["faithfulness_rate"])
        self.assertEqual(report["human_review"]["faithfulness_rate_reviewed_count"], 0)

    def test_rejects_empty_and_invalid_k(self):
        with self.assertRaises(ValueError):
            evaluate_file(self.path, k=0)


if __name__ == "__main__":
    unittest.main()
