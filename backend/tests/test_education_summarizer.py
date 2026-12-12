import json

import pytest

from app.services.education_summarizer import (
    _parse_map_record,
    _remove_invalid_page_citations,
    _style_instructions,
    _map_prompt,
    extract_page_numbers,
    split_educational_text,
    summarize_educational_content,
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


def test_split_educational_text_preserves_page_markers():
    source = "\n".join(
        [
            "--- Page 1 ---",
            "Matrix multiplication is defined by the row-column product.",
            "--- Page 2 ---",
            "The determinant is a scalar associated with a square matrix.",
            "--- Page 3 ---",
            "An eigenvalue satisfies A v = lambda v.",
        ]
    )

    chunks = split_educational_text(source, limit=115)

    assert all(len(chunk) <= 115 for chunk in chunks)
    combined = "\n".join(chunks)
    assert extract_page_numbers(combined) == [1, 2, 3]
    assert "A v = lambda v" in combined


def test_extract_page_numbers_preserves_source_order_and_deduplicates():
    source = "--- Page 2 ---\nA\n--- Page 1 ---\nB\n--- Page 2 ---\nC"
    assert extract_page_numbers(source) == [2, 1]


def test_summary_styles_have_distinct_learning_purposes():
    quick = _style_instructions("quick")
    detailed = _style_instructions("detailed")
    exam = _style_instructions("exam")

    assert "Quick Revision" in quick
    assert "assumptions" in detailed and "worked examples" in detailed
    assert "practice questions" in exam
    assert len({quick, detailed, exam}) == 3


def test_unknown_summary_style_is_rejected():
    with pytest.raises(ValueError, match="quick, detailed or exam"):
        _style_instructions("flashcards")


def test_map_records_drop_page_numbers_not_present_in_source():
    raw = json.dumps(
        {
            "concepts": [
                {"name": "Matrix", "source_pages": [1, 99]},
            ],
            "formulas": [],
        }
    )

    result = _parse_map_record(raw, 1, "--- Page 1 ---\nA matrix is a rectangular array.")

    assert result["concepts"][0]["source_pages"] == [1]
    assert result["segment_pages"] == [1]


def test_final_summary_page_citations_are_validated():
    summary = "The determinant is defined on square matrices [Page 1]. Extra claim [Page 9]."
    assert _remove_invalid_page_citations(summary, {1}) == (
        "The determinant is defined on square matrices [Page 1]. Extra claim ."
    )


@pytest.mark.asyncio
async def test_summarizer_maps_even_a_short_document_before_synthesis():
    class FakeSarvamClient:
        def __init__(self):
            self.calls = []

        async def chat_completion(self, messages, **kwargs):
            self.calls.append((messages, kwargs))
            if kwargs.get("response_format") == {"type": "json_object"}:
                return json.dumps(
                    {
                        "topic_outline": ["Matrices"],
                        "concepts": [
                            {
                                "name": "Matrix",
                                "explanation": "A rectangular array of values.",
                                "importance": "core",
                                "source_pages": [1],
                            }
                        ],
                        "definitions": [],
                        "formulas": [],
                        "processes": [],
                        "worked_examples": [],
                        "tables": [],
                        "uncertainties": [],
                    }
                )
            return "## Quick Revision\nA matrix is a rectangular array [Page 1]."

    client = FakeSarvamClient()
    result = await summarize_educational_content(
        "--- Page 1 ---\nA matrix is a rectangular array of values.",
        style="quick",
        response_language="bn",
        client=client,
    )

    assert len(client.calls) == 2
    assert client.calls[0][1]["response_format"] == {"type": "json_object"}
    assert "Bengali" in client.calls[0][0][-1]["content"]
    assert "Bengali" in client.calls[1][0][-1]["content"]
    assert "[Page 1]" in result


@pytest.mark.asyncio
async def test_summarizer_rejects_empty_and_oversized_material():
    class NeverCalledClient:
        async def chat_completion(self, *args, **kwargs):
            raise AssertionError("The model should not be called for invalid input.")

    with pytest.raises(ValueError, match="no readable"):
        await summarize_educational_content(
            "   ", style="quick", response_language="en", client=NeverCalledClient()
        )

    with pytest.raises(ValueError, match="too long"):
        await summarize_educational_content(
            "x" * 72_001, style="quick", response_language="en", client=NeverCalledClient()
        )



def test_map_prompt_keeps_extraction_in_source_language_and_preserves_math_context():
    prompt = _map_prompt(
        "--- Page 3 ---\\nEigenvalues satisfy Av = \\u03bbv.\\nA = [[1, 2], [3, 4]]",
        1,
        1,
        "Bengali",
    )

    assert "NOT a translation stage" in prompt
    assert "topic_context" in prompt
    assert "entries_as_rows" in prompt
    assert "row/column order" in prompt
    assert "Bengali" in prompt


def test_map_record_normalizes_matrix_and_formula_categories_and_page_refs():
    raw = json.dumps(
        {
            "formulas": [
                {
                    "name": "Eigenvalue relation",
                    "exact_expression": "Av = lambda v",
                    "topic_context": "Eigenvalues",
                    "source_pages": [2, 88],
                }
            ],
            "matrices": [
                {
                    "name": "A",
                    "dimensions": "2x2",
                    "entries_as_rows": [["1", "2"], ["3", "4"]],
                    "topic_context": "Worked example",
                    "source_pages": [2],
                }
            ],
            "concepts": None,
        }
    )

    result = _parse_map_record(raw, 1, "--- Page 2 ---\\nEigenvalue example")

    assert result["formulas"][0]["source_pages"] == [2]
    assert result["matrices"][0]["entries_as_rows"] == [["1", "2"], ["3", "4"]]
    assert result["matrices"][0]["source_pages"] == [2]
    assert result["concepts"] == []
    assert result["segment_pages"] == [2]
