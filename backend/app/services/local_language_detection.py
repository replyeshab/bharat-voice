"""Conservative document-language inference from script distributions.

This module uses local Unicode script distributions and a conservative Lingua
classifier for Latin-script text. Shared scripts and low-confidence language pairs
abstain and require user confirmation; script identity alone is not language identity.
"""
from __future__ import annotations

import unicodedata
from functools import lru_cache
from typing import Any

from lingua import Language, LanguageDetectorBuilder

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
_LINGUA_CODES = {
    Language.BENGALI: "bn",
    Language.ENGLISH: "en",
    Language.GUJARATI: "gu",
    Language.HINDI: "hi",
    Language.MARATHI: "mr",
    Language.PUNJABI: "pa",
    Language.TAMIL: "ta",
    Language.TELUGU: "te",
    Language.URDU: "ur",
}


@lru_cache(maxsize=1)
def _latin_language_detector():
    return LanguageDetectorBuilder.from_languages(*_LINGUA_CODES.keys()).build()


def _detect_latin_language(text: str) -> tuple[str | None, float | None]:
    """Identify supported Latin-script text locally; abstain on close candidates."""
    letters = [char for char in text or "" if char.isalpha()]
    latin_ratio = sum("LATIN" in unicodedata.name(char, "") for char in letters) / max(len(letters), 1)
    if len(letters) < 80 or latin_ratio < 0.70:
        return None, None
    try:
        ranked = _latin_language_detector().compute_language_confidence_values(text)
    except Exception:
        return None, None
    ranked = [item for item in ranked if item.language in _LINGUA_CODES]
    if not ranked:
        return None, None
    top = ranked[0]
    runner_up = ranked[1].value if len(ranked) > 1 else 0.0
    score = float(top.value)
    if score < 0.78 or score - float(runner_up) < 0.18:
        return None, score
    return _LINGUA_CODES[top.language], score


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
    """Detect distinctive scripts or sufficiently confident local Latin-script language."""
    script, purity, letters = _script_distribution(text)
    language = None
    confidence = None
    if script in _UNAMBIGUOUS_SCRIPT_LANGUAGES and purity >= 0.82 and letters >= 80:
        language = script
        confidence = round(purity, 4)
    elif script == "latin_or_mixed":
        language, score = _detect_latin_language(text)
        confidence = round(score, 4) if score is not None else None

    return {
        "language": language,
        "confidence": confidence,
        "script_family": script,
        "script_purity": round(purity, 4),
        "needs_review": language is None,
    }
