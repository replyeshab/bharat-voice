import json
import tempfile
import unittest
from pathlib import Path

from app.evaluation.metrics import evaluate_case, evaluate_jsonl, mrr_at_k, ndcg_at_k, precision_at_k, recall_at_k


class BharatVoiceEvaluationTests(unittest.TestCase):
    def test_retrieval_metrics(self):
        relevant = {"page2-chunk1", "page3-chunk2"}
        retrieved = ["page2-chunk1", "noise", "page3-chunk2"]
        self.assertAlmostEqual(precision_at_k(retrieved, relevant, 3), 2 / 3)
        self.assertEqual(recall_at_k(retrieved, relevant, 3), 1.0)
        self.assertEqual(mrr_at_k(retrieved, relevant, 3), 1.0)
        self.assertGreater(ndcg_at_k(retrieved, relevant, 3), 0.9)

    def test_human_review_rates_are_not_guessed(self):
        row = {"relevant_chunk_ids": ["c1"], "retrieved_chunk_ids": ["c1"],
               "human_review": {"faithful": True, "answer_relevant": False, "citation_supported": True}}
        result = evaluate_case(row, 5)
        self.assertIs(result["faithfulness"], True)
        self.assertIs(result["answer_relevance"], False)

    def test_jsonl_aggregates_only_reviewed_answers(self):
        rows = [
            {"relevant_chunk_ids": ["c1"], "retrieved_chunk_ids": ["c1"], "latency_ms": 20,
             "human_review": {"faithful": True, "answer_relevant": True, "citation_supported": None}},
            {"relevant_chunk_ids": ["c2"], "retrieved_chunk_ids": ["noise"], "latency_ms": 40,
             "human_review": {"faithful": False, "answer_relevant": None, "citation_supported": False}},
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "eval.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result = evaluate_jsonl(path, 5)
        self.assertEqual(result["case_count"], 2)
        self.assertEqual(result["faithfulness_rate"], 0.5)
        self.assertEqual(result["faithfulness_rate_reviewed_count"], 2)
        self.assertEqual(result["citation_support_rate_reviewed_count"], 1)
        self.assertEqual(result["mean_latency_ms"], 30.0)

    def test_empty_dataset_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.jsonl"
            path.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                evaluate_jsonl(path)


if __name__ == "__main__":
    unittest.main()
