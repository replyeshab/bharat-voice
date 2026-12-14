"""Optional offline mathematical-formula transcription candidates.

This adapter recognises only formula-like line crops. Its output is explicitly
unverified and is never allowed to overwrite the primary OCR transcription.
"""
from __future__ import annotations

import asyncio
import re
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from app.core.config import settings

_FORMULA_HINT = re.compile(
    r"(?:[=∑∫√≤≥≠≈∞±÷×∂∇∏∈∉]|"
    r"\\\\(?:frac|sum|int|sqrt|lim|prod|begin|alpha|beta|theta)|"
    r"[A-Za-z0-9]\s*[\^_]\s*[A-Za-z0-9]|"
    r"\b(?:sin|cos|tan|log|ln)\s*\()",
    re.IGNORECASE,
)
_ENGINE: Any | None = None
_ENGINE_PATH: str | None = None
_ENGINE_LOCK = threading.Lock()


class LocalMathOCRError(RuntimeError):
    """Raised when a requested local formula recognizer is unavailable."""


async def prepare_math_model_path() -> Path | None:
    """Resolve a pre-mounted or SHA-256-verified private-B2 model directory."""
    if not settings.math_ocr_enabled:
        return None
    configured = (settings.math_ocr_model_path or "").strip()
    if configured:
        path = Path(configured).expanduser().resolve()
        if path.is_dir() and any(path.iterdir()):
            return path
        raise LocalMathOCRError("MATH_OCR_MODEL_PATH does not contain a local model.")

    try:
        from app.services.model_artifacts import prepare_model_artifact

        artifact_root = await prepare_model_artifact("pix2text")
    except Exception as exc:
        raise LocalMathOCRError(
            "Local formula OCR is enabled but its Pix2Text model is not available in private B2 storage."
        ) from exc

    candidates = [
        artifact_root / "mfr-1.5-onnx",
        artifact_root / "pix2text" / "mfr-1.5-onnx",
    ]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    raise LocalMathOCRError(
        "The private Pix2Text archive must contain the mfr-1.5-onnx model directory."
    )


def _load_engine(model_path: Path):
    global _ENGINE, _ENGINE_PATH
    resolved = str(model_path.resolve())
    with _ENGINE_LOCK:
        if _ENGINE is not None and _ENGINE_PATH == resolved:
            return _ENGINE
        try:
            from pix2text import LatexOCR

            _ENGINE = LatexOCR(
                model_dir=resolved,
                model_backend="onnx",
                device=settings.math_ocr_device or "cpu",
                more_model_configs={"provider": "CPUExecutionProvider"},
            )
            _ENGINE_PATH = resolved
            return _ENGINE
        except Exception as exc:
            _ENGINE = None
            _ENGINE_PATH = None
            raise LocalMathOCRError(
                "The local Pix2Text formula model could not be loaded. Check the optional math-ocr dependencies and model files."
            ) from exc


def _candidate_crop(
    image: Image.Image,
    block: dict[str, Any],
) -> Image.Image | None:
    bbox = block.get("bbox_norm")
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        left, top, right, bottom = [float(value) for value in bbox]
    except (TypeError, ValueError):
        return None
    x0 = max(0, min(image.width - 1, int(left * image.width)))
    y0 = max(0, min(image.height - 1, int(top * image.height)))
    x1 = max(x0 + 1, min(image.width, int(right * image.width)))
    y1 = max(y0 + 1, min(image.height, int(bottom * image.height)))
    pad_x = max(8, int((x1 - x0) * 0.08))
    pad_y = max(8, int((y1 - y0) * 0.18))
    return image.crop((
        max(0, x0 - pad_x),
        max(0, y0 - pad_y),
        min(image.width, x1 + pad_x),
        min(image.height, y1 + pad_y),
    )).convert("RGB")


def recognize_formula_candidates(
    image: Image.Image,
    blocks: list[dict[str, Any]],
    page_number: int,
    model_path: Path | None,
    max_candidates: int = 12,
) -> list[dict[str, Any]]:
    """Return review-only LaTeX candidates from formula-like OCR lines."""
    if model_path is None:
        return []
    candidate_blocks = [
        block for block in blocks
        if _FORMULA_HINT.search(str(block.get("text") or ""))
    ][:max_candidates]
    if not candidate_blocks:
        return []

    engine = _load_engine(model_path)
    output: list[dict[str, Any]] = []
    for index, block in enumerate(candidate_blocks):
        crop = _candidate_crop(image, block)
        if crop is None:
            continue
        try:
            result = engine.recognize(crop, batch_size=1, use_post_process=True)
            candidate = str(result.get("text") or "").strip()
            score = float(result.get("score") or 0.0)
        except Exception:
            candidate = ""
            score = 0.0
        output.append({
            "page": page_number,
            "region_id": f"p{page_number}-formula-{index}",
            "source_region_id": block.get("block_id"),
            "bbox_norm": block.get("bbox_norm"),
            "ocr_text": block.get("text") or "",
            "candidate_latex": candidate[:4000] or None,
            "candidate_score": round(max(0.0, min(score, 1.0)), 4),
            "status": "candidate_unverified" if candidate else "needs_human_review",
            "needs_human_review": True,
            "recognizer": "Pix2Text MFR-1.5 (local)",
        })
    return output
