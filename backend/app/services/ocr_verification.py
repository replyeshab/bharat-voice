"""Independent OCR cross-checks for extracted newspaper text.

The first OCR transcript is immutable. Tesseract is used as an independent
second recognizer on each cropped text block; disagreements are flagged and
never silently substituted into the source transcript.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any

from PIL import Image, ImageOps
import pytesseract
from pytesseract import TesseractError, TesseractNotFoundError


_TESSERACT_LANGUAGES = {
    "en": "eng",
    "bn": "ben+eng",
    "hi": "hin+eng",
    "gu": "guj+eng",
    "kn": "kan+eng",
    "ml": "mal+eng",
    "mr": "mar+eng",
    "or": "ori+eng",
    "pa": "pan+eng",
    "ta": "tam+eng",
    "te": "tel+eng",
    "ur": "urd+eng",
    "sa": "san+eng",
}
_MAX_BLOCKS_PER_PAGE = 80


def _normalise_for_comparison(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(re.findall(r"[^\W_]+", value, flags=re.UNICODE))


def _number_fingerprint(value: str) -> list[str]:
    output: list[str] = []
    for token in re.findall(r"\d+(?:[.,]\d+)*", unicodedata.normalize("NFKC", value or "")):
        digits = []
        for char in token:
            try:
                digits.append(str(unicodedata.digit(char)))
            except (TypeError, ValueError):
                digits.append(char)
        output.append("".join(digits))
    return output


def compare_ocr_text(primary: str, independent: str) -> dict[str, Any]:
    """Compare two OCR candidates without treating either as ground truth."""
    left = _normalise_for_comparison(primary)
    right = _normalise_for_comparison(independent)
    if not left or not right:
        return {
            "status": "disagreement",
            "similarity": 0.0,
            "numbers_match": _number_fingerprint(primary) == _number_fingerprint(independent),
            "needs_human_review": True,
        }
    similarity = SequenceMatcher(None, left, right, autojunk=False).ratio()
    numbers_match = _number_fingerprint(primary) == _number_fingerprint(independent)
    if numbers_match and similarity >= 0.82:
        status = "corroborated"
    elif not numbers_match or similarity < 0.75:
        status = "disagreement"
    else:
        status = "partial_agreement"
    return {
        "status": status,
        "similarity": round(similarity, 4),
        "numbers_match": numbers_match,
        "needs_human_review": status != "corroborated",
    }


def _crop_block(image: Image.Image, bbox: Any) -> Image.Image | None:
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        left, top, right, bottom = [float(item) for item in bbox]
    except (TypeError, ValueError):
        return None
    x0 = max(0, min(image.width - 1, int(left * image.width)))
    y0 = max(0, min(image.height - 1, int(top * image.height)))
    x1 = max(x0 + 1, min(image.width, int(right * image.width)))
    y1 = max(y0 + 1, min(image.height, int(bottom * image.height)))
    pad_x = max(4, int((x1 - x0) * 0.025))
    pad_y = max(4, int((y1 - y0) * 0.12))
    crop = image.crop((
        max(0, x0 - pad_x), max(0, y0 - pad_y),
        min(image.width, x1 + pad_x), min(image.height, y1 + pad_y),
    )).convert("RGB")
    if crop.width < 12 or crop.height < 10:
        return None
    return ImageOps.expand(crop, border=8, fill="white")


def verify_ocr_blocks(
    image: Image.Image,
    blocks: list[dict[str, Any]],
    source_language: str,
) -> dict[str, Any]:
    """Attach a second-engine comparison to each text block; never rewrite text."""
    language = (source_language or "").lower().replace("_", "-").split("-", 1)[0]
    tess_language = _TESSERACT_LANGUAGES.get(language)
    summary = {
        "provider": "Tesseract (independent local second pass)",
        "language": language or "unknown",
        "checked": 0,
        "corroborated": 0,
        "disagreement": 0,
        "partial_agreement": 0,
        "not_verified": 0,
        "needs_review": 0,
        "coverage_limited": False,
        "source_text_immutable": True,
    }
    text_blocks = [
        block for block in blocks
        if isinstance(block, dict) and str(block.get("text") or "").strip()
    ]
    for index, block in enumerate(text_blocks):
        primary = str(block.get("text") or "")
        verification: dict[str, Any]
        if not tess_language:
            verification = {
                "status": "not_verified",
                "reason": "no_independent_tesseract_model_for_language",
                "needs_human_review": True,
            }
        elif index >= _MAX_BLOCKS_PER_PAGE:
            summary["coverage_limited"] = True
            verification = {
                "status": "not_verified",
                "reason": "per_page_verification_budget_exceeded",
                "needs_human_review": True,
            }
        else:
            crop = _crop_block(image, block.get("bbox_norm"))
            if crop is None:
                verification = {
                    "status": "not_verified",
                    "reason": "missing_or_invalid_region_coordinates",
                    "needs_human_review": True,
                }
            else:
                try:
                    candidate = pytesseract.image_to_string(
                        crop, lang=tess_language, config="--oem 1 --psm 6"
                    ).strip()
                    verification = {
                        **compare_ocr_text(primary, candidate),
                        "independent_candidate": candidate[:1600] or None,
                        "reason": None if candidate else "second_engine_returned_empty_text",
                    }
                    if not candidate:
                        verification["status"] = "disagreement"
                        verification["needs_human_review"] = True
                except (TesseractError, TesseractNotFoundError, OSError) as exc:
                    verification = {
                        "status": "not_verified",
                        "reason": f"second_engine_unavailable:{type(exc).__name__}",
                        "needs_human_review": True,
                    }
        block["ocr_verification"] = verification
        status = verification["status"]
        summary[status] = summary.get(status, 0) + 1
        summary["checked"] += int(status != "not_verified")
        summary["needs_review"] += int(bool(verification.get("needs_human_review")))
    return summary



def mark_blocks_unverified(
    blocks: list[dict[str, Any]],
    reason: str,
    provider: str = "no independent OCR cross-check",
) -> dict[str, Any]:
    """Fail closed when a genuinely independent second recognizer is unavailable."""
    summary = {
        "provider": provider,
        "checked": 0,
        "corroborated": 0,
        "disagreement": 0,
        "partial_agreement": 0,
        "not_verified": 0,
        "needs_review": 0,
        "coverage_limited": False,
        "source_text_immutable": True,
    }
    for block in blocks:
        if not isinstance(block, dict) or not str(block.get("text") or "").strip():
            continue
        block["ocr_verification"] = {
            "status": "not_verified",
            "reason": reason,
            "needs_human_review": True,
        }
        summary["not_verified"] += 1
        summary["needs_review"] += 1
    return summary
