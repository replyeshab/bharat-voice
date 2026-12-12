from types import MethodType

import pytest

from app.services.sarvam import (
    SarvamClient,
    SarvamProviderError,
    _mask_delimited_math,
    _restore_delimited_math,
)


def test_math_mask_only_protects_explicit_tex_delimiters():
    source = r"Evaluate \(x^2 + y_1\), compare $x^2$, then check ordinary $100 pricing."
    masked, protected = _mask_delimited_math(source)

    assert len(protected) == 2
    assert all(token in masked for token in protected)
    assert r"\(x^2 + y_1\)" not in masked
    assert "$x^2$" not in masked
    assert "$100" in masked
    assert _restore_delimited_math(masked, protected) == source

def test_math_restore_fails_closed_when_translation_changes_placeholder():
    masked, protected = _mask_delimited_math(r"Equation: \[E = mc^2\]")
    token = next(iter(protected))

    with pytest.raises(SarvamProviderError, match="altered a protected mathematical"):
        _restore_delimited_math(masked.replace(token, "equation"), protected)


@pytest.mark.asyncio
async def test_sarvam_translate_restores_original_equation_exactly():
    client = object.__new__(SarvamClient)
    sent_payloads = []

    async def fake_post_json(self, path, payload, timeout=60.0):
        sent_payloads.append((path, payload))
        return {"translated_text": payload["input"].replace("Please evaluate", "कृपया मूल्यांकन करें")}

    client._post_json = MethodType(fake_post_json, client)
    source = r"Please evaluate \(x^2 + y_1\) carefully."

    translated = await client.translate(source, "en", "hi")

    assert len(sent_payloads) == 1
    translated_input = sent_payloads[0][1]["input"]
    assert "BVXMATHSPAN0000QXZ" in translated_input
    assert r"\(x^2 + y_1\)" not in translated_input
    assert translated == r"कृपया मूल्यांकन करें \(x^2 + y_1\) carefully."
