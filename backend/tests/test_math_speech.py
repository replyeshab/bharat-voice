from app.services.math_speech import verbalize_latex, verbalize_math_for_speech


def test_verbalize_common_latex_fraction_and_derivative():
    spoken = verbalize_latex(r"\frac{d}{dx}")
    assert "fraction d over dx" in spoken


def test_verbalize_superscripts_roots_and_greek_symbols():
    spoken = verbalize_latex(r"\alpha + x^{2} + \sqrt{y}")
    assert "alpha" in spoken
    assert "x squared" in spoken
    assert "square root of y" in spoken


def test_verbalize_math_only_inside_explicit_display_delimiters():
    spoken = verbalize_math_for_speech("The result is $$x^2$$ for the next step.")
    assert spoken == "The result is x squared for the next step."


def test_verbalizer_leaves_plain_prose_unchanged():
    sentence = "Read the document carefully before answering."
    assert verbalize_math_for_speech(sentence) == sentence


def test_verbalizer_preserves_source_expression_outside_speech_copy():
    expression = r"\frac{a+b}{c}"
    spoken = verbalize_math_for_speech("Formula: $$" + expression + "$$")
    assert expression not in spoken
    assert "fraction" in spoken
    assert "over" in spoken
