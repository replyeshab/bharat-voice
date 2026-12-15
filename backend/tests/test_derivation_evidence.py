from app.services.derivation_evidence import build_concept_evidence


def test_adds_verbatim_formula_ocr_as_separate_cited_evidence():
    source = "--- Page 2 ---\nThe identity is:\nE = mc^2\nwhere m is mass."
    evidence = build_concept_evidence(
        [(1, "An introduction.")],
        [{
            "page": 2,
            "paddle_ocr_formula_text": "E = mc^2",
            "vision_latex_candidate": r"E=mc^2",
        }],
        source,
    )

    assert evidence == [
        {
            "reference_id": 1,
            "page_number": 1,
            "text": "An introduction.",
            "evidence_kind": "ocr_text",
        },
        {
            "reference_id": 2,
            "page_number": 2,
            "text": "E = mc^2",
            "evidence_kind": "verbatim_formula_ocr",
        },
    ]


def test_formula_match_is_whitespace_insensitive_but_not_fuzzy():
    evidence = build_concept_evidence(
        [],
        [
            {"page": 1, "paddle_ocr_formula_text": "a + b = c"},
            {"page": 2, "paddle_ocr_formula_text": "x + y = z"},
        ],
        "--- Page 1 ---\na\n+ b = c\n",
    )

    assert [item["text"] for item in evidence] == ["a + b = c"]


def test_formula_match_is_case_sensitive_for_mathematical_symbols():
    evidence = build_concept_evidence(
        [],
        [{"page": 1, "paddle_ocr_formula_text": "A = 2"}],
        "--- Page 1 ---\na = 2",
    )

    assert evidence == []


def test_formula_candidate_must_match_its_own_page():
    evidence = build_concept_evidence(
        [],
        [{"page": 2, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"}],
        "--- Page 1 ---\nx^2 + y^2 = z^2\n--- Page 2 ---\nA different formula appears here.",
    )

    assert evidence == []


def test_same_formula_on_different_pages_keeps_both_page_citations():
    evidence = build_concept_evidence(
        [],
        [
            {"page": 1, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
            {"page": 2, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
        ],
        "--- Page 1 ---\nx^2 + y^2 = z^2\n--- Page 2 ---\nx^2 + y^2 = z^2",
    )

    assert [item["page_number"] for item in evidence] == [1, 2]


def test_formula_substring_inside_longer_expression_is_rejected():
    evidence = build_concept_evidence(
        [],
        [{"page": 1, "paddle_ocr_formula_text": "x = 2"}],
        "--- Page 1 ---\nx = 20",
    )

    assert evidence == []


def test_complete_formula_component_in_a_system_can_be_matched():
    evidence = build_concept_evidence(
        [],
        [{"page": 1, "paddle_ocr_formula_text": "x = 2"}],
        "--- Page 1 ---\nx = 2, y = 3",
    )

    assert [item["text"] for item in evidence] == ["x = 2"]


def test_secondary_latex_candidate_is_never_promoted_to_evidence():
    evidence = build_concept_evidence(
        [],
        [{
            "page": 3,
            "paddle_ocr_formula_text": "",
            "vision_latex_candidate": r"\frac{1}{2}",
        }],
        "--- Page 3 ---\nThe source contains no readable formula.",
    )

    assert evidence == []


def test_duplicate_formula_ocr_on_same_page_is_added_only_once():
    evidence = build_concept_evidence(
        [(1, "Existing source context.")],
        [
            {"page": 2, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
            {"page": 2, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
        ],
        "--- Page 2 ---\nPythagoras: x^2 + y^2 = z^2",
    )

    assert len(evidence) == 2
    assert evidence[-1]["page_number"] == 2


def test_formula_without_an_explicit_page_marker_is_rejected():
    evidence = build_concept_evidence(
        [],
        [{"page": 1, "paddle_ocr_formula_text": "a + b = c"}],
        "a + b = c",
    )

    assert evidence == []
