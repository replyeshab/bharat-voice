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
        "a\n+ b = c",
    )

    assert [item["text"] for item in evidence] == ["a + b = c"]


def test_secondary_latex_candidate_is_never_promoted_to_evidence():
    evidence = build_concept_evidence(
        [],
        [{
            "page": 3,
            "paddle_ocr_formula_text": "",
            "vision_latex_candidate": r"\\frac{1}{2}",
        }],
        "The source contains no readable formula.",
    )

    assert evidence == []


def test_duplicate_formula_ocr_is_added_only_once():
    evidence = build_concept_evidence(
        [(1, "Existing source context.")],
        [
            {"page": 2, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
            {"page": 4, "paddle_ocr_formula_text": "x^2 + y^2 = z^2"},
        ],
        "Pythagoras: x^2 + y^2 = z^2",
    )

    assert len(evidence) == 2
    assert evidence[-1]["page_number"] == 2
