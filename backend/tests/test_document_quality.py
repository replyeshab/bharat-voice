import pytest

from app.evaluation.document_quality import (
    box_iou,
    character_error_rate,
    evaluate_document_quality,
    formula_exact_match,
    matrix_metrics,
    normalized_formula_edit_distance,
    region_detection_metrics,
    word_error_rate,
)


def test_cer_and_wer_use_reference_denominators():
    assert character_error_rate("cat", "cut") == pytest.approx(1 / 3)
    assert word_error_rate("a small cat", "a cat") == pytest.approx(1 / 3)
    assert character_error_rate("", "x") == 1.0


def test_formula_comparison_only_normalizes_whitespace_and_wrappers():
    assert formula_exact_match(r"\( x + 1 \)", "x+1")
    assert not formula_exact_match(r"x^{2}", r"x^2")
    assert normalized_formula_edit_distance("x+1", "x+2") > 0


def test_matrix_metrics_preserve_dimensions_and_cell_positions():
    exact = matrix_metrics([[1, 2], [3, 4]], [[1, 2], [3, 4]])
    assert exact["dimensions_match"] is True
    assert exact["entry_accuracy"] == 1.0
    assert exact["exact_matrix_match"] is True

    swapped = matrix_metrics([[1, 2], [3, 4]], [[1, 3], [2, 4]])
    assert swapped["dimensions_match"] is True
    assert swapped["entry_accuracy"] == 0.5
    assert swapped["exact_matrix_match"] is False

    wrong_shape = matrix_metrics([[1, 2], [3, 4]], [[1, 2, 3], [4]])
    assert wrong_shape["dimensions_match"] is False


def test_region_detection_matches_once_and_respects_class_and_iou():
    result = region_detection_metrics(
        [{"kind": "formula", "bbox": [0, 0, 10, 10]}],
        [
            {"kind": "figure", "bbox": [0, 0, 10, 10]},
            {"kind": "formula", "bbox": [1, 1, 9, 9]},
        ],
        iou_threshold=0.5,
    )
    assert result["true_positive"] == 1
    assert result["false_positive"] == 1
    assert result["false_negative"] == 0
    assert box_iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0


def test_document_quality_reports_language_stratified_results():
    report = evaluate_document_quality([
        {
            "language": "bn",
            "reference_text": "বাংলা লেখা",
            "predicted_text": "বাংলা লেখা",
            "reference_formulas": ["x+1"],
            "predicted_formulas": ["x + 1"],
            "reference_matrices": [[[1, 2]]],
            "predicted_matrices": [[[1, 2]]],
            "reference_regions": [{"kind": "formula", "bbox": [0, 0, 10, 10]}],
            "predicted_regions": [{"kind": "formula", "bbox": [0, 0, 10, 10]}],
        },
        {
            "language": "en",
            "reference_text": "A formula",
            "predicted_text": "A formula",
        },
    ])
    assert report["case_count"] == 2
    assert report["per_language"]["bn"]["mean_cer"] == 0.0
    assert report["per_language"]["bn"]["formula_exact_match_rate"] == 1.0
    assert report["per_language"]["bn"]["matrix_dimension_accuracy"] == 1.0
    assert report["per_language"]["bn"]["region_detection"]["f1"] == 1.0


def test_stem_formula_precision_penalizes_extra_hallucinated_candidates():
    report = evaluate_document_quality([{
        "language": "en",
        "reference_text": "x = 1",
        "predicted_text": "x = 1",
        "reference_formulas": ["x=1"],
        "predicted_formulas": ["x = 1", "x = 2"],
    }])
    metrics = report["per_language"]["en"]["formula_detection"]
    assert metrics["true_positive"] == 1
    assert metrics["false_positive"] == 1
    assert metrics["false_negative"] == 0
    assert metrics["precision"] == pytest.approx(0.5)
    assert metrics["recall"] == pytest.approx(1.0)


def test_stem_matrix_precision_penalizes_extra_matrix_predictions():
    report = evaluate_document_quality([{
        "language": "en",
        "reference_text": "A is a matrix.",
        "predicted_text": "A is a matrix.",
        "reference_matrices": [[[1, 0], [0, 1]]],
        "predicted_matrices": [
            [[1, 0], [0, 1]],
            [[1, 2], [3, 4]],
        ],
    }])
    metrics = report["per_language"]["en"]["matrix_detection"]
    assert metrics["true_positive"] == 1
    assert metrics["false_positive"] == 1
    assert metrics["false_negative"] == 0
    assert metrics["precision"] == pytest.approx(0.5)
    assert metrics["recall"] == pytest.approx(1.0)


def test_stem_precision_uses_one_to_one_matching_for_duplicate_formulas():
    report = evaluate_document_quality([{
        "language": "en",
        "reference_text": "x = 1",
        "predicted_text": "x = 1",
        "reference_formulas": ["x=1"],
        "predicted_formulas": ["x=1", "x=1"],
    }])
    metrics = report["per_language"]["en"]["formula_detection"]
    assert metrics["true_positive"] == 1
    assert metrics["false_positive"] == 1
    assert metrics["precision"] == pytest.approx(0.5)
