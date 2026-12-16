from app.services.local_math_verification import verify_formula_candidate


def test_equivalent_linear_equations_are_recognised_without_gpu():
    result = verify_formula_candidate("2*x = 4", "x = 2")
    assert result["status"] == "equivalent_under_supported_algebra"
    assert result["needs_human_review"] is True


def test_different_equations_are_not_marked_equivalent():
    result = verify_formula_candidate("x + 1 = 3", "x + 1 = 4")
    assert result["status"] == "not_equivalent_under_supported_algebra"


def test_latex_and_unsupported_notation_remain_unverified():
    result = verify_formula_candidate(r"\\frac{x}{2}=3", r"\\frac{x}{2}=3")
    assert result["status"] == "unable_to_verify"


def test_untrusted_python_expressions_are_never_evaluated():
    result = verify_formula_candidate("__import__('os') = 1", "x = 1")
    assert result["status"] == "unable_to_verify"
