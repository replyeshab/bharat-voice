import pytest

from app.evaluation.retrieval_tuning import (
    evaluate_retrieval_parameters,
    load_jsonl_dataset,
    select_dataset_split,
)
from app.services import learning_retrieval
from app.services.learning_retrieval import (
    EvidenceDocument,
    RetrievalParameters,
    retrieve_evidence,
    retrieve_evidence_across_documents,
)


def test_ranked_retrieval_exposes_scores_and_stable_chunk_ids():
    documents = [
        EvidenceDocument(
            "doc-a",
            "calculus.pdf",
            "--- Page 1 ---\nGradient descent updates parameters using the negative gradient.\n\n"
            "A separate section describes matrix multiplication.",
        )
    ]

    evidence = retrieve_evidence_across_documents(
        documents, "How does gradient descent update parameters?", limit=3
    )

    assert evidence
    assert evidence[0].chunk_id == "doc-a:p1:c1"
    assert evidence[0].reference_id == 1
    assert evidence[0].retrieval_method == "bm25"
    assert evidence[0].bm25_score > 0
    assert evidence[0].score >= evidence[-1].score


def test_dense_retrieval_can_retrieve_semantic_passage_without_keyword_overlap(monkeypatch):
    source = (
        "--- Page 1 ---\nGradient descent updates parameters in an optimization algorithm.\n\n"
        "An iterative method adjusts parameters to minimize a loss function."
    )
    monkeypatch.setattr(
        learning_retrieval,
        "_dense_similarities",
        lambda question, texts, model_name: [0.05, 0.92],
    )
    parameters = RetrievalParameters(
        dense_enabled=True,
        lexical_weight=0.3,
        dense_weight=0.7,
        dense_min_similarity=0.15,
    )

    evidence = retrieve_evidence(
        source, "gradient descent parameter update", limit=2, parameters=parameters
    )

    assert evidence
    assert evidence[0].text.startswith("An iterative method")
    assert evidence[0].retrieval_method == "hybrid"
    assert evidence[0].dense_score == 0.92


def test_cross_encoder_reranks_the_fused_candidate_list(monkeypatch):
    source = (
        "--- Page 1 ---\nGradient descent is an optimization algorithm.\n\n"
        "An iterative method adjusts parameters to minimize a loss function."
    )
    monkeypatch.setattr(
        learning_retrieval,
        "_reranker_scores",
        lambda question, texts, model_name: [0.98 if text.startswith("An iterative method") else 0.05 for text in texts],
    )
    parameters = RetrievalParameters(
        reranker_enabled=True,
        reranker_weight=0.9,
    )

    evidence = retrieve_evidence(
        source, "How are model parameters optimized?", limit=2, parameters=parameters
    )

    assert evidence[0].text.startswith("An iterative method")
    assert evidence[0].retrieval_method == "bm25_reranked"
    assert evidence[0].reranker_score == 0.98


def test_retrieval_parameters_reject_invalid_values():
    with pytest.raises(ValueError):
        RetrievalParameters(bm25_k1=0)
    with pytest.raises(ValueError):
        RetrievalParameters(bm25_b=1.2)
    with pytest.raises(ValueError):
        RetrievalParameters(lexical_weight=0, dense_weight=0)


def test_parameter_sweep_reports_metrics_for_each_effective_parameter():
    cases = [
        {
            "query": "What does gradient descent minimize?",
            "language": "en",
            "documents": [{
                "document_id": "doc-a",
                "document_name": "ml.pdf",
                "text": "--- Page 1 ---\nGradient descent minimizes a loss function by updating parameters.",
            }],
            "relevant_chunk_ids": ["doc-a:p1:c1"],
        },
        {
            "query": "Gradient descent loss?",
            "language": "bn",
            "documents": [{
                "document_id": "doc-b",
                "document_name": "ml-bn.pdf",
                "text": "--- Page 1 ---\nGradient descent minimizes a loss function.",
            }],
            "relevant_chunk_ids": ["doc-b:p1:c1"],
        },
    ]
    base = RetrievalParameters()
    report = evaluate_retrieval_parameters(
        cases,
        base_parameters=base,
        parameter_values={"bm25_k1": [1.2, 1.8], "bm25_b": [0.5]},
        k=5,
    )

    assert report["case_count"] == 2
    assert len(report["trials"]) == 4
    assert set(report["trials"][0]["per_language"]) == {"en", "bn"}
    for trial in report["trials"]:
        assert trial["metrics"]["recall_at_k"] == 1.0
        assert trial["per_language"]["en"]["recall_at_k"] == 1.0
        assert "mrr_at_k" in trial["metrics"]
        assert "ndcg_at_k" in trial["metrics"]
        assert "p95_latency_ms" in trial["metrics"]


def test_dataset_loader_requires_reviewed_relevance_ids(tmp_path):
    path = tmp_path / "retrieval.jsonl"
    path.write_text(
        '{"query":"question","documents":[{"document_id":"d","text":"text"}],'
        '"relevant_chunk_ids":["d:p1:c1"]}\n',
        encoding="utf-8",
    )

    rows = load_jsonl_dataset(path)
    assert len(rows) == 1
    assert rows[0]["relevant_chunk_ids"] == ["d:p1:c1"]



def test_retrieval_split_selection_prevents_accidental_train_test_mixing():
    cases = [
        {"split": "train", "query": "train"},
        {"split": "dev", "query": "dev"},
        {"split": "test", "query": "test"},
    ]
    assert [row["query"] for row in select_dataset_split(cases, "train")] == ["train"]
    assert [row["query"] for row in select_dataset_split(cases, "test")] == ["test"]
    assert len(select_dataset_split(cases, "all")) == 3
    with pytest.raises(ValueError, match="split must"):
        select_dataset_split(cases, "other")
