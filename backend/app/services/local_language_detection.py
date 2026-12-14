"""Conservative document-language inference from script distributions.

This module only assigns languages when the Unicode script is distinctive for one
of the supported languages. Shared scripts and Latin text abstain and require a
user-selected language; script identity alone is not treated as language identity.
"""
from __future__ import annotations

from typing import Any

_SCRIPT_RANGES = {
    "bn": (0x0980, 0x09FF),  # Bengali and Assamese share this block: never auto-label.
    "gu": (0x0A80, 0x0AFF),
    "pa": (0x0A00, 0x0A7F),
    "hi": (0x0900, 0x097F),  # Devanagari shared by several languages: never auto-label.
    "ta": (0x0B80, 0x0BFF),
    "te": (0x0C00, 0x0C7F),
    "kn": (0x0C80, 0x0CFF),
    "ml": (0x0D00, 0x0D7F),
    "or": (0x0B00, 0x0B7F),
    "ur": (0x0600, 0x06FF),  # Arabic-derived script is not unique to Urdu.
}
_UNAMBIGUOUS_SCRIPT_LANGUAGES = {"gu", "pa", "ta", "te", "kn", "ml", "or"}


def _script_distribution(text: str) -> tuple[str | None, float, int]:
    counts = {code: 0 for code in _SCRIPT_RANGES}
    letters = 0
    for char in text or "":
        if not char.isalpha():
            continue
        letters += 1
        point = ord(char)
        for code, (start, end) in _SCRIPT_RANGES.items():
            if start <= point <= end:
                counts[code] += 1
                break
    if letters < 30:
        return None, 0.0, letters
    code, count = max(counts.items(), key=lambda item: item[1])
    purity = count / max(letters, 1)
    if purity < 0.65:
        return "latin_or_mixed", purity, letters
    return code, purity, letters


def detect_document_language(text: str) -> dict[str, Any]:
    """Return a language only for a sufficiently dominant, distinctive script."""
    script, purity, letters = _script_distribution(text)
    language = (
        script
        if script in _UNAMBIGUOUS_SCRIPT_LANGUAGES and purity >= 0.82 and letters >= 80
        else None
    )
    return {
        "language": language,
        "confidence": None,
        "script_family": script,
        "script_purity": round(purity, 4),
        "needs_review": language is None,
    }
