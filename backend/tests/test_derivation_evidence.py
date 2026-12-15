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


def test_prioritizes_exact_formula_chunk_and_same_page_derivation_context():
    from app.services.derivation_evidence import prioritize_concept_chunks

    chunks = [
        (1, "Introduction to calculus."),
        (2, "Earlier theorem and assumptions."),
        (3, "Worked example."),
        (4, "Probability notes."),
        (5, "Linear algebra overview."),
        (8, "The derivative is obtained from the previous identity."),
        (8, "Displayed equation: x = 2"),
        (9, "Applications and conclusion."),
        (10, "Appendix notes."),
    ]
    selected = prioritize_concept_chunks(
        chunks,
        [{"page": 8, "paddle_ocr_formula_text": "x = 2"}],
        "--- Page 1 ---\nIntroduction.\n--- Page 2 ---\nEarlier theorem and assumptions.\n--- Page 3 ---\nWorked example.\n--- Page 4 ---\nProbability notes.\n--- Page 5 ---\nLinear algebra overview.\n--- Page 8 ---\nThe derivative is obtained from the previous identity.\nDisplayed equation: x = 2\n--- Page 9 ---\nApplications and conclusion.\n--- Page 10 ---\nAppendix notes.",
        max_chunks=4,
    )

    assert (8, "Displayed equation: x = 2") in selected
    assert (8, "The derivative is obtained from the previous identity.") in selected
    assert len(selected) == 4
    assert any(page not in {8} for page, _ in selected)


def test_formula_context_selector_does_not_trust_secondary_latex_candidates():
    from app.services.derivation_evidence import prioritize_concept_chunks

    chunks = [(page, f"Section {page}") for page in range(1, 13)]
    selected = prioritize_concept_chunks(
        chunks,
        [{"page": 11, "vision_latex_candidate": r"x^2 + y^2 = z^2"}],
        "\\n".join(f"--- Page {page} ---\\nSection {page}" for page in range(1, 13)),
        max_chunks=4,
    )

    # Without verbatim Paddle OCR evidence, keep document-wide sampling instead
    # of letting an unverified Qwen/Pix2Text suggestion bias tutor context.
    assert [page for page, _ in selected] == [1, 5, 8, 12]


def test_formula_context_selector_samples_document_when_no_formula_is_detected():
    from app.services.derivation_evidence import prioritize_concept_chunks

    chunks = [(page, f"Section {page}") for page in range(1, 13)]
    source = "\\n".join(f"--- Page {page} ---\\nSection {page}" for page in range(1, 13))
    selected = prioritize_concept_chunks(chunks, [], source, max_chunks=4)

    assert [page for page, _ in selected] == [1, 5, 8, 12]


def test_formula_context_selector_handles_zero_limit():
    from app.services.derivation_evidence import prioritize_concept_chunks

    assert prioritize_concept_chunks([(1, "x = 1")], [], "x = 1", max_chunks=0) == []


def test_formula_context_selector_rejects_unmarked_fallback_page_number():
    from app.services.derivation_evidence import prioritize_concept_chunks

    chunks = [(1, f"Section {page}") for page in range(1, 13)]
    selected = prioritize_concept_chunks(
        chunks,
        [{"page": 1, "paddle_ocr_formula_text": "x = 2"}],
        "x = 2\n" + "\n".join(f"Section {page}" for page in range(1, 13)),
        max_chunks=4,
    )

    assert [chunk for _, chunk in selected] == [
        "Section 1", "Section 5", "Section 8", "Section 12"
    ]


def test_formula_context_selector_requires_formula_to_match_its_own_page():
    from app.services.derivation_evidence import prioritize_concept_chunks

    chunks = [(page, f"Section {page}") for page in range(1, 13)]
    source = "--- Page 1 ---\nx = 2\n" + "\n".join(
        f"--- Page {page} ---\nSection {page}" for page in range(2, 13)
    )
    selected = prioritize_concept_chunks(
        chunks,
        [{"page": 2, "paddle_ocr_formula_text": "x = 2"}],
        source,
        max_chunks=4,
    )

    assert [page for page, _ in selected] == [1, 5, 8, 12]
