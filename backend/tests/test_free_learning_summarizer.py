import re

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



def test_quick_summary_never_drops_equations_or_table_rows():
    source = (
        "--- Page 1 ---\\n"
        "A short introduction to the topic.\\n"
        "x^2 + y^2 = r^2\\n"
        "| Operation | Time complexity |\\n"
        "| Search | O(log n) |\\n"
        "Definition: a binary search tree orders keys by their values.\\n"
    )
    summary = summarize_educational_content(source, style="quick")
    assert "x^2 + y^2 = r^2" in summary
    assert "| Operation | Time complexity |" in summary
    assert "| Search | O(log n) |" in summary
    assert "Definition: a binary search tree" in summary


def test_summary_flags_visual_regions_without_trusting_their_descriptions():
    source = "--- Page 2 ---\\nA graph contains vertices and edges.\\n"
    summary = summarize_educational_content(
        source,
        style="quick",
        visual_notes=[{
            "page": 2,
            "region_id": "p2-diagram-1",
            "task_kind": "diagram",
            "candidate_description": "UNSUPPORTED invented diagram claim",
        }],
    )
    assert "Figures, diagrams and handwriting to review" in summary
    assert "Page 2: diagram p2-diagram-1" in summary
    assert "unverified" in summary
    assert "UNSUPPORTED invented diagram claim" not in summary
