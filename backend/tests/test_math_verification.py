import json

import pytest

from app.services.education_summarizer import _verify_math_records


@pytest.mark.asyncio
async def test_math_verifier_marks_source_supported_formula_without_rewriting_it():
    class FakeModel:
        async def chat_completion(self, messages, **kwargs):
            return json.dumps(
                {
                    "formula_checks": [
                        {"index": 0, "verified": True, "reason": "The source shows this exact expression."}
                    ],
                    "matrix_checks": [],
                }
            )

    original = r"\sum_{i=1}^{n} x_i"
    record = {
        "formulas": [{"name": "Sum", "exact_expression": original}],
        "matrices": [],
    }

    result = await _verify_math_records(FakeModel(), "The source prints the sum formula.", record)

    assert result["formulas"][0]["exact_expression"] == original
    assert result["formulas"][0]["verification_status"] == "verified"


@pytest.mark.asyncio
async def test_math_verifier_fails_closed_when_it_cannot_verify_a_formula():
    class FailedModel:
        async def chat_completion(self, messages, **kwargs):
            raise RuntimeError("provider unavailable")

    record = {
        "formulas": [{"name": "Unclear formula", "exact_expression": "x^2 = ?"}],
        "matrices": [],
    }

    result = await _verify_math_records(FailedModel(), "A blurry handwritten expression.", record)

    assert result["formulas"][0]["verification_status"] == "needs_review"
    assert "could not confirm" in result["formulas"][0]["verification_note"]
