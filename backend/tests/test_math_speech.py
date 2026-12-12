import pytest

from app.services.math_speech import verbalize_latex


def test_verbalizes_fraction_and_nested_expressions():
    spoken = verbalize_latex(r"\frac{x+1}{y^2}")

    assert "fraction" in spoken
    assert "over" in spoken
    assert "x plus 1" in spoken
    assert "y to the power of 2" in spoken
    assert "\\" not in spoken
    assert "{" not in spoken


def test_verbalizes_roots_greek_symbols_and_comparison_operators():
    spoken = verbalize_latex(r"\sqrt{\alpha^2+\beta^2} \leq 1")

    assert "square root of" in spoken
    assert "alpha" in spoken
    assert "beta" in spoken
    assert "less than or equal to" in spoken


def test_verbalizes_matrix_rows_and_columns():
    spoken = verbalize_latex(r"\begin{bmatrix}1 & 2\\3 & 4\end{bmatrix}")

    assert "matrix" in spoken
    assert "row 1" in spoken
    assert "row 2" in spoken
    assert "1" in spoken and "4" in spoken


def test_verbalizes_sum_and_integral_commands():
    summation = verbalize_latex(r"\sum_{i=1}^{n} i")
    integral = verbalize_latex(r"\int_0^1 x^2\,dx")

    assert "summation" in summation
    assert "subscript i equals 1" in summation
    assert "to the power of n" in summation
    assert "integral" in integral
    assert "to the power of 2" in integral


def test_verbalizer_handles_empty_and_wrapped_math():
    assert verbalize_latex("   ") == ""
    assert verbalize_latex(r"\(x^2\)") == "x to the power of 2"
    assert verbalize_latex("$a+b$") == "a plus b"


def test_verbalizer_never_returns_raw_tex_delimiters_or_braces():
    spoken = verbalize_latex(r"\frac{d}{dx} f(x)")

    assert "\\" not in spoken
    assert "{" not in spoken
    assert "}" not in spoken
