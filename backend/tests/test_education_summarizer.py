import json

import pytest

from app.services.education_summarizer import (
    _parse_map_record,
    _remove_invalid_page_citations,
    _remove_unverified_claim_lines,
    _style_instructions,
    _map_prompt,
    extract_page_numbers,
    normalize_concept_map,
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
                {"name": "Matrix", "source_excerpt": "A matrix is a rectangular array.", "source_pages": [1, 99]},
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


def test_source_evidence_filter_excludes_unmatched_excerpts_and_formulas():
    raw = json.dumps({
        "concepts": [{
            "name": "Invented concept",
            "explanation": "Unsupported.",
            "source_excerpt": "This quotation is not in the document.",
        }],
        "formulas": [{
            "name": "Invented formula",
            "exact_expression": "x = 99",
            "source_excerpt": "The document states x = 2 exactly.",
        }],
    })

    result = _parse_map_record(raw, 1, "--- Page 1 ---\nThe document states x = 2 exactly.")

    assert result["concepts"] == []
    assert result["formulas"] == []
    assert any("excluded" in item for item in result["uncertainties"])


def test_unverified_summary_claims_remove_the_containing_line():
    draft = "## Notes\nThe matrix is square.\nThe determinant is always positive."
    cleaned, removed, unresolved = _remove_unverified_claim_lines(
        draft,
        ["The determinant is always positive."],
    )

    assert cleaned == "## Notes\nThe matrix is square."
    assert removed == 1
    assert unresolved == 0


@pytest.mark.asyncio
async def test_summarizer_fails_closed_when_no_extracted_claim_has_source_evidence():
    class UnsupportedExtractor:
        def __init__(self):
            self.calls = 0

        async def chat_completion(self, messages, **kwargs):
            self.calls += 1
            return json.dumps({
                "topic_outline": ["Invented topic"],
                "concepts": [{
                    "name": "Invented concept",
                    "explanation": "This fact is not in the source.",
                    "source_excerpt": "A sentence that does not appear in the OCR.",
                }],
                "definitions": [],
                "formulas": [],
                "matrices": [],
                "processes": [],
                "worked_examples": [],
                "tables": [],
                "uncertainties": [],
            })

    client = UnsupportedExtractor()
    result = await summarize_educational_content(
        "--- Page 1 ---\nThe OCR text is unreadable and incomplete.",
        style="quick",
        response_language="en",
        client=client,
    )

    assert "Source text needs review" in result
    assert "could not verify enough extracted facts" in result
    assert client.calls == 1



@pytest.mark.asyncio
async def test_summarizer_maps_even_a_short_document_before_synthesis():
    class FakeSarvamClient:
        def __init__(self):
            self.calls = []

        async def chat_completion(self, messages, **kwargs):
            self.calls.append((messages, kwargs))
            if len(self.calls) == 3:
                return json.dumps({"unsupported_claims": [], "uncertain_claims": []})
            if kwargs.get("response_format") == {"type": "json_object"}:
                return json.dumps(
                    {
                        "topic_outline": ["Matrices"],
                        "concepts": [
                            {
                                "name": "Matrix",
                                "explanation": "A rectangular array of values.",
                                "importance": "core",
                                "source_excerpt": "A matrix is a rectangular array of values.",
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

    assert len(client.calls) == 3
    assert client.calls[0][1]["response_format"] == {"type": "json_object"}
    assert "Bengali" in client.calls[0][0][-1]["content"]
    assert "Bengali" in client.calls[1][0][-1]["content"]
    assert "OCR evidence" in client.calls[2][0][-1]["content"]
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



def test_map_prompt_preserves_source_language_and_requests_contextual_math_records():
    prompt = _map_prompt(
        "--- Page 3 ---\nEigenvalues satisfy Av = λv.\nA = [[1, 2], [3, 4]]",
        1,
        1,
        "Bengali",
    )

    assert "NOT a translation stage" in prompt
    assert "preserve source-language wording" in prompt
    assert "topic_context" in prompt
    assert "entries_as_rows" in prompt
    assert "row/column order" in prompt
    assert "Bengali" in prompt


@pytest.mark.parametrize(
    "category",
    [
        "topic_outline",
        "concepts",
        "definitions",
        "formulas",
        "matrices",
        "processes",
        "worked_examples",
        "tables",
        "uncertainties",
    ],
)
@pytest.mark.parametrize("malformed_value", [None, "not-a-list", {}, 17])
def test_map_record_normalizes_malformed_categories(category, malformed_value):
    raw = json.dumps({category: malformed_value})
    result = _parse_map_record(raw, 1, "--- Page 1 ---\nA source passage.")

    assert result[category] == []
    assert result["segment_pages"] == [1]


def test_map_record_preserves_matrix_row_order_and_filters_page_provenance():
    raw = json.dumps(
        {
            "formulas": [
                {
                    "name": "Eigenvalue relation",
                    "exact_expression": "Av = λv",
                    "topic_context": "Eigenvalues",
                    "source_excerpt": "Eigenvalue example: Av = λv",
                    "source_pages": [2, 88],
                }
            ],
            "matrices": [
                {
                    "name": "A",
                    "dimensions": "2x2",
                    "entries_as_rows": [["1", "2"], ["3", "4"]],
                    "topic_context": "Worked example",
                    "source_excerpt": "Eigenvalue example uses matrix A with entries 1 2 3 4.",
                    "source_pages": [2],
                }
            ],
        }
    )

    result = _parse_map_record(raw, 1, "--- Page 2 ---\nEigenvalue example: Av = λv. Eigenvalue example uses matrix A with entries 1 2 3 4.")

    assert result["formulas"][0]["source_pages"] == [2]
    assert result["matrices"][0]["entries_as_rows"] == [["1", "2"], ["3", "4"]]
    assert result["matrices"][0]["source_pages"] == [2]
    assert result["segment_pages"] == [2]


@pytest.mark.parametrize("raw", ["not-json", "[]", "null", "17"])
def test_map_record_handles_invalid_or_non_object_model_responses(raw):
    result = _parse_map_record(raw, 1, "--- Page 1 ---\nSource text")

    assert result["matrices"] == []
    assert result["formulas"] == []
    assert result["segment_pages"] == [1]


@pytest.mark.asyncio
async def test_summarizer_retries_malformed_structured_extraction_and_keeps_visual_evidence():
    class RetryClient:
        def __init__(self):
            self.calls = []

        async def chat_completion(self, messages, **kwargs):
            self.calls.append((messages, kwargs))
            call_number = len(self.calls)
            if call_number == 1:
                return "{not valid JSON"
            if call_number == 4:
                return json.dumps({"unsupported_claims": [], "uncertain_claims": []})
            if kwargs.get("response_format") == {"type": "json_object"}:
                return json.dumps({
                    "topic_outline": ["Differentiation"],
                    "concepts": [{
                        "name": "Derivative",
                        "explanation": "Rate of change.",
                        "source_excerpt": "The derivative measures a rate of change.",
                    }],
                    "definitions": [],
                    "formulas": [{
                        "name": "Power rule",
                        "exact_expression": "d(x^n)/dx = n x^(n-1)",
                        "variables_and_units": "n is a constant exponent",
                        "assumptions_and_conditions": "Where the derivative exists",
                        "topic_context": "Differentiation",
                        "source_excerpt": "Power rule: d(x^n)/dx = n x^(n-1)",
                        "uncertainties": [],
                        "source_pages": [1],
                    }],
                    "matrices": [],
                    "processes": [],
                    "worked_examples": [],
                    "tables": [],
                    "uncertainties": [],
                })
            return "## Detailed notes\nThe derivative measures a rate of change [Page 1]."

    visual_notes = [{
        "page": 1,
        "detected_kind": "formula",
        "status": "model_interpretation_unverified",
        "needs_human_review": True,
        "pix2text_latex_candidate": "n x^{n-1}",
    }]
    client = RetryClient()

    result = await summarize_educational_content(
        "--- Page 1 ---\nPower rule: d(x^n)/dx = n x^(n-1). The derivative measures a rate of change.",
        style="detailed",
        response_language="en",
        client=client,
        visual_notes=visual_notes,
    )

    assert len(client.calls) == 4
    assert "valid JSON object" in client.calls[1][0][0]["content"]
    final_prompt = client.calls[2][0][-1]["content"]
    assert "OCR evidence" in client.calls[3][0][-1]["content"]
    assert "visual_region_observations" in final_prompt
    assert "n x^{n-1}" in final_prompt
    assert "[Page 1]" in result


def test_concept_map_validation_drops_invalid_edges_and_pages():
    raw = json.dumps({
        "nodes": [
            {"id": "a", "label": "Input", "detail": "Source signal", "source_pages": [1, 9]},
            {"id": "b", "label": "Output", "detail": "Produced result", "source_pages": [1]},
            {"id": "bad id!", "label": "Ignored", "source_pages": [1]},
        ],
        "edges": [
            {"from": "a", "to": "b", "label": "feeds"},
            {"from": "a", "to": "missing", "label": "invalid"},
            {"from": "b", "to": "b", "label": "self-loop"},
        ],
    })

    result = normalize_concept_map(raw, {1})

    assert result is not None
    assert [node["id"] for node in result["nodes"]] == ["a", "b"]
    assert result["nodes"][0]["source_pages"] == [1]
    assert result["edges"] == [{"from": "a", "to": "b", "label": "feeds"}]


@pytest.mark.parametrize("raw", ["not-json", "[]", '{"nodes": [], "edges": []}'])
def test_concept_map_validation_rejects_unusable_graphs(raw):
    assert normalize_concept_map(raw, {1}) is None
