"""Offline language identification with conservative abstention.

Lingua runs locally and contains its language profiles in the installed package.
The result is a suggestion, not a guarantee; script collisions remain reviewable.
"""
from __future__ import annotations

import threading
from typing import Any

_LANGUAGES = {
    "en": "ENGLISH",
    "bn": "BENGALI",
    "gu": "GUJARATI",
    "hi": "HINDI",
    "mr": "MARATHI",
    "pa": "PUNJABI",
    "ta": "TAMIL",
    "te": "TELUGU",
    "ur": "URDU",
}
_DETECTOR_CACHE: dict[tuple[str, ...], Any] = {}
_LOCK = threading.Lock()

_SCRIPT_RANGES = {
    "bn": (0x0980, 0x09FF),
    "gu": (0x0A80, 0x0AFF),
    "pa": (0x0A00, 0x0A7F),
    "hi": (0x0900, 0x097F),
    "ta": (0x0B80, 0x0BFF),
    "te": (0x0C00, 0x0C7F),
    "kn": (0x0C80, 0x0CFF),
    "ml": (0x0D00, 0x0D7F),
    "or": (0x0B00, 0x0B7F),
    "ur": (0x0600, 0x06FF),
}


def _script_family(text: str) -> str | None:
    counts = {code: 0 for code in _SCRIPT_RANGES}
    letters = 0
    for char in text:
        if not char.isalpha():
            continue
        letters += 1
        point = ord(char)
        for code, (start, end) in _SCRIPT_RANGES.items():
            if start <= point <= end:
                counts[code] += 1
                break
    if letters < 30:
        return None
    code, count = max(counts.items(), key=lambda item: item[1])
    if count / letters < 0.60:
        return "latin"
    return code


def _get_detector(candidate_codes: tuple[str, ...]):
    key = tuple(sorted(candidate_codes))
    with _LOCK:
        if key in _DETECTOR_CACHE:
            return _DETECTOR_CACHE[key]
        try:
            from lingua import Language, LanguageDetectorBuilder

            languages = [
                getattr(Language, _LANGUAGES[code])
                for code in candidate_codes
                if code in _LANGUAGES and hasattr(Language, _LANGUAGES[code])
            ]
            if not languages:
                return None
            detector = (
                LanguageDetectorBuilder.from_languages(*languages)
                .with_preloaded_language_models()
                .build()
            )
            _DETECTOR_CACHE[key] = detector
            return detector
        except (ImportError, AttributeError, RuntimeError):
            return None


def detect_document_language(text: str) -> dict[str, Any]:
    """Return a conservative language suggestion, or abstain for ambiguous scripts."""
    source = (text or "").strip()
    script = _script_family(source)
    if script is None or len(source) < 80:
        return {"language": None, "confidence": None, "script_family": script, "needs_review": True}

    if script == "latin":
        candidates = ("en",)
    elif script == "hi":
        candidates = ("hi", "mr")
    elif script == "ur":
        candidates = ("ur",)
    elif script in {"bn", "gu", "pa", "ta", "te"}:
        candidates = (script,)
    else:
        # This detector does not cover Assamese, Odia, Kannada or Malayalam. Do not
        # map a shared script to a language that merely happens to have a model.
        return {
            "language": None,
            "confidence": None,
            "script_family": script,
            "needs_review": True,
        }

    detector = _get_detector(candidates)
    if detector is None:
        return {"language": None, "confidence": None, "script_family": script, "needs_review": True}

    try:
        from lingua import Language

        predictions = detector.compute_language_confidence_values(source[:12000])
        if not predictions:
            raise ValueError("No language predictions")
        best = predictions[0]
        best_name = str(best.language.name)
        code = next(
            (item for item, enum_name in _LANGUAGES.items() if enum_name == best_name),
            None,
        )
        confidence = float(best.value)
        margin = confidence - float(predictions[1].value) if len(predictions) > 1 else confidence
        # A single candidate cannot distinguish unmodelled languages sharing the same script.
        if script == "latin" or script == "ur":
            if confidence < 0.88:
                code = None
        elif confidence < 0.62 or margin < 0.14:
            code = None
        return {
            "language": code,
            "confidence": round(confidence, 4),
            "script_family": script,
            "needs_review": code is None or script in {"bn", "ur"},
        }
    except (ImportError, AttributeError, TypeError, ValueError, RuntimeError):
        return {"language": None, "confidence": None, "script_family": script, "needs_review": True}
