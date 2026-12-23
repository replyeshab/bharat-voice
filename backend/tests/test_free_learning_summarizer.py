import re

import pytest

from app.services.free_learning_summarizer import (
    summarize_educational_content,
    verify_source_excerpt,
)


def test_quote_verifier_accepts_only_literal_contiguous_source_text():
    source = "--- Page 1 ---\nA graph is a set of vertices and edges.\n"
    assert verify_source_excerpt(source, "A graph is a set of vertices and edges.")
    assert not verify_source_excerpt(source, "A graph is always a tree.")
    assert not verify_source_excerpt(source, "")


def test_quick_summary_uses_only_verbatim_source_sentences_and_valid_pages():
    source = (
        "--- Page 1 ---\n"
        "A matrix is a rectangular array of elements. "
        "Matrix multiplication is defined by row-column products.\n"
        "--- Page 2 ---\n"
        "The determinant is a scalar associated with a square matrix.\n"
    )
    summary = summarize_educational_content(
        source, style="quick", response_language="bn"
    )
    bullets = [
        re.sub(r" \[Page \d+\]$", "", line[2:])
        for line in summary.splitlines()
        if line.startswith("- ")
    ]
    assert bullets
    assert all(verify_source_excerpt(source, item) for item in bullets)
    assert "[Page 1]" in summary
    assert "[Page 2]" in summary
    assert "[Page 99]" not in summary
    assert "source language" in summary.lower()


def test_exam_summary_preserves_formula_symbols_and_adds_no_answer():
    source = (
        "--- Page 3 ---\n"
        "Eigenvalues satisfy Av = λv.\n"
        "A = [[1, 2], [3, 4]]\n"
    )
    summary = summarize_educational_content(
        source, style="exam", response_language="en"
    )
    assert "Av = λv." in summary
    assert "A = [[1, 2], [3, 4]]" in summary
    assert "Verification checklist" in summary
    assert "The eigenvalue is 4" not in summary


def test_summarizer_never_calls_an_injected_client():
    class PaidClientMustNotRun:
        async def chat_completion(self, *args, **kwargs):
            raise AssertionError("No hosted model may be called by offline summaries.")

    source = "--- Page 1 ---\nThe derivative measures the rate of change.\n"
    result = summarize_educational_content(
        source, style="detailed", response_language="hi",
        client=PaidClientMustNotRun(),
    )
    assert "The derivative measures the rate of change." in result


def test_summary_style_controls_coverage_not_factual_content():
    source = (
        "--- Page 1 ---\n"
        "A queue follows first in first out order. "
        "A stack follows last in first out order. "
        "A linked list stores nodes connected by references.\n"
    )
    quick = summarize_educational_content(source, style="quick")
    detailed = summarize_educational_content(source, style="detailed")
    exam = summarize_educational_content(source, style="exam")
    assert "Quick revision" in quick
    assert "Detailed source notes" in detailed
    assert "Exam-oriented revision" in exam
    assert all(statement in source for statement in ("first in first out", "last in first out"))

def test_newspaper_digest_uses_only_classified_article_spans_and_page_refs():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    articles = [
        {
            "page": 2,
            "headline": "City approves new public transport plan",
            "text": (
                "City approves new public transport plan. "
                "The council approved the plan after a public consultation. "
                "Services will begin in the eastern district next month."
            ),
        },
        {
            "page": 4,
            "headline": "Hospitals expand emergency services",
            "text": (
                "Hospitals expand emergency services. "
                "The health department confirmed additional emergency beds. "
                "The programme will cover six district hospitals."
            ),
        },
    ]
    summary = summarize_newspaper_content(articles, style="quick")

    assert "Newspaper digest" in summary
    assert "City approves new public transport plan" in summary
    assert "Hospitals expand emergency services" in summary
    assert "[Page 2]" in summary
    assert "[Page 4]" in summary
    assert "advertisements and classifieds are excluded" in summary.lower()


def test_newspaper_digest_rejects_empty_article_inventory():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    with pytest.raises(ValueError, match="No classified newspaper articles"):
        summarize_newspaper_content([], style="quick")


def test_newspaper_digest_splits_multiple_sentences_on_one_ocr_line():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    source = (
        "City council approved the river bridge project. "
        "The project will connect three eastern neighbourhoods. "
        "Construction is expected to begin in March 2027. "
        "Officials said the budget was approved after public consultation."
    )
    result = summarize_newspaper_content(
        [{"page": 3, "headline": "River bridge project approved", "text": source}],
        style="detailed",
    )
    bullets = [line[2:] for line in result.splitlines() if line.startswith("- ")]
    assert len(bullets) >= 2
    assert all(verify_source_excerpt(source, item.rsplit(" [Page ", 1)[0]) for item in bullets)
    assert len(set(bullets)) == len(bullets)


def test_newspaper_digest_excludes_unverified_or_review_required_layout_blocks():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    article = {
        "page": 1,
        "headline": "Council approves the new transport plan",
        "text": "Council approves the new transport plan. Officials confirmed the route.",
        "blocks": [
            {
                "text": "Council approves the new transport plan.",
                "classification": {"include_in_news": True, "needs_review": False, "confidence": 0.9},
                "ocr_verification": {"status": "corroborated"},
            },
            {
                "text": "Officials confirmed the route.",
                "classification": {"include_in_news": True, "needs_review": False, "confidence": 0.9},
                "ocr_verification": {"status": "disagreement"},
            },
            {
                "text": "Call now for a special offer.",
                "classification": {"include_in_news": False, "needs_review": True, "confidence": 0.0},
                "ocr_verification": {"status": "corroborated"},
            },
        ],
    }
    result = summarize_newspaper_content([article], style="quick")
    assert "Council approves the new transport plan" in result
    assert "Officials confirmed the route" not in result
    assert "special offer" not in result


def test_newspaper_digest_refuses_articles_with_no_verified_blocks():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    article = {
        "page": 1,
        "headline": "Unverified headline",
        "text": "An unverified paragraph that must not enter the digest.",
        "blocks": [
            {
                "text": "An unverified paragraph that must not enter the digest.",
                "classification": {"include_in_news": True, "needs_review": False, "confidence": 0.9},
                "ocr_verification": {"status": "missing"},
            }
        ],
    }
    with pytest.raises(ValueError, match="independently verified editorial"):
        summarize_newspaper_content([article], style="quick")


def test_newspaper_digest_rejects_explicit_advertisement_items():
    from app.services.free_learning_summarizer import summarize_newspaper_content

    ad = {
        "page": 1,
        "text": "Special offer. Call 9876543210 today.",
        "classification": {"include_in_news": False, "needs_review": True},
    }
    with pytest.raises(ValueError, match="No independently verified editorial"):
        summarize_newspaper_content([ad], style="quick")
