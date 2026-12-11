from app.services.education_summarizer import (
    _style_instructions,
    split_educational_text,
)


def test_split_educational_text_preserves_tokens_and_respects_limit():
    paragraphs = [
        f"Topic {index}: " + ("technical_term formula x = y " * 45)
        for index in range(5)
    ]
    source = "\n\n".join(paragraphs)

    chunks = split_educational_text(source, limit=420)

    assert len(chunks) > 1
    assert all(0 < len(chunk) <= 420 for chunk in chunks)
    assert " ".join(source.split()) == " ".join(" ".join(chunks).split())
    for index in range(5):
        assert f"Topic {index}:" in " ".join(chunks)


def test_summary_styles_have_distinct_learning_purposes():
    quick = _style_instructions("quick")
    detailed = _style_instructions("detailed")
    exam = _style_instructions("exam")

    assert "Quick Revision" in quick
    assert "assumptions, derivations, formulas" in detailed
    assert "practice questions" in exam
    assert len({quick, detailed, exam}) == 3


def test_unknown_summary_style_is_rejected():
    try:
        _style_instructions("flashcards")
    except ValueError as exc:
        assert "quick, detailed or exam" in str(exc)
    else:
        raise AssertionError("Unsupported summary style should be rejected")
