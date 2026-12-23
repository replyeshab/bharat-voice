from app.services.ocr_verification import compare_ocr_text


def test_ocr_verification_corroborates_matching_text_and_numbers():
    result = compare_ocr_text(
        "The council approved 42 projects in April 2027.",
        "The council approved 42 projects in April 2027.",
    )
    assert result["status"] == "corroborated"
    assert result["numbers_match"] is True
    assert result["needs_human_review"] is False


def test_ocr_verification_flags_numeric_disagreement_even_with_similar_words():
    result = compare_ocr_text(
        "The council approved 42 projects in April 2027.",
        "The council approved 47 projects in April 2027.",
    )
    assert result["status"] == "disagreement"
    assert result["numbers_match"] is False
    assert result["needs_human_review"] is True


def test_ocr_verification_flags_text_disagreement():
    result = compare_ocr_text(
        "The council approved the water project.",
        "The council rejected the railway proposal.",
    )
    assert result["status"] == "disagreement"
    assert result["needs_human_review"] is True


def test_ocr_verification_does_not_accept_empty_second_pass():
    result = compare_ocr_text("The city approved a project.", "")
    assert result["status"] == "disagreement"
    assert result["needs_human_review"] is True
