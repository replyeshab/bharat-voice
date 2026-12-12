"""Selective image understanding for formula, figure and diagram regions.

Only page regions already flagged by layout metadata or math/visual heuristics are
sent to the image-capable model. OCR text remains the source transcript; VLM
outputs are attached as unverified observations and never silently overwrite it.
"""
from __future__ import annotations

import asyncio
import io
import json
import re
from threading import Lock
from typing import Any

import fitz
from PIL import Image

from app.core.config import settings
from app.services.sarvam import SarvamClient

VISUAL_TAGS = ("formula", "equation", "math", "figure", "diagram", "chart", "graph", "image", "illustration", "picture", "photo", "photograph")
MATH_SIGNAL = re.compile(
    r"(?:\\(?:frac|sqrt|sum|int|lim|begin)|[=<>≤≥≠≈∑∫√∞∂∇]|[A-Za-z0-9)]\s*[_^][{A-Za-z0-9(])"
)

_PIX2TEXT_LOCK = Lock()
_PIX2TEXT_ENGINE: Any = None
_PIX2TEXT_INITIALIZED = False
_PIX2TEXT_ERROR: str | None = None


def _recognize_formula_with_pix2text(image_bytes: bytes, *, mixed: bool) -> tuple[str | None, str]:
    """Run optional local Pix2Text MFR in a worker thread; never block the event loop."""
    global _PIX2TEXT_ENGINE, _PIX2TEXT_INITIALIZED, _PIX2TEXT_ERROR
    if not settings.math_ocr_enabled:
        return None, "disabled"
    with _PIX2TEXT_LOCK:
        if not _PIX2TEXT_INITIALIZED:
            _PIX2TEXT_INITIALIZED = True
            try:
                from pix2text import Pix2Text

                _PIX2TEXT_ENGINE = Pix2Text.from_config(
                    enable_formula=True,
                    enable_table=False,
                    device=settings.math_ocr_device,
                )
            except ImportError:
                _PIX2TEXT_ERROR = "Pix2Text is not installed. Install the optional backend math-ocr extra."
            except Exception as exc:
                _PIX2TEXT_ERROR = str(exc)[:240]
        if _PIX2TEXT_ENGINE is None:
            return None, "unavailable"
        try:
            with Image.open(io.BytesIO(image_bytes)) as opened:
                crop = opened.convert("RGB")
            result = (
                _PIX2TEXT_ENGINE.recognize_text_formula(crop, return_text=True)
                if mixed
                else _PIX2TEXT_ENGINE.recognize_formula(crop, return_text=True)
            )
            if isinstance(result, str) and result.strip():
                return result.strip(), "candidate_returned"
            if isinstance(result, list):
                rendered = "\n".join(str(item).strip() for item in result if str(item).strip())
                if rendered:
                    return rendered, "candidate_returned"
            return None, "no_candidate"
        except Exception as exc:
            _PIX2TEXT_ERROR = str(exc)[:240]
            return None, "failed"


def _candidate_kind(block: dict[str, Any]) -> str | None:
    tag = str(block.get("layout_tag") or "").lower()
    text = str(block.get("text") or "")
    if any(token in tag for token in ("figure", "diagram", "chart", "graph", "image", "illustration", "picture", "photo", "photograph")):
        return "figure"
    if any(token in tag for token in ("formula", "equation", "math")):
        return "formula"
    if "table" in tag and isinstance(block.get("confidence"), (int, float)) and block["confidence"] < 0.78:
        return "table"
    if MATH_SIGNAL.search(text):
        return "formula"
    confidence = block.get("confidence")
    if isinstance(confidence, (int, float)) and confidence < 0.62 and len(text.strip()) >= 8:
        return "low_confidence_region"
    return None


def _region_crop(
    document: fitz.Document,
    page_index: int,
    page_metadata: dict[str, Any],
    block: dict[str, Any],
) -> bytes | None:
    if page_index < 0 or page_index >= document.page_count:
        return None
    page = document.load_page(page_index)
    rect = page.rect
    bbox = block.get("bbox_norm")
    if isinstance(bbox, list) and len(bbox) == 4:
        try:
            x1, y1, x2, y2 = (float(value) for value in bbox)
            clip = fitz.Rect(
                rect.x0 + max(0.0, min(1.0, x1)) * rect.width,
                rect.y0 + max(0.0, min(1.0, y1)) * rect.height,
                rect.x0 + max(0.0, min(1.0, x2)) * rect.width,
                rect.y0 + max(0.0, min(1.0, y2)) * rect.height,
            )
        except (TypeError, ValueError):
            return None
    else:
        coordinates = block.get("coordinates")
        width = page_metadata.get("image_width")
        height = page_metadata.get("image_height")
        if not isinstance(coordinates, dict) or not width or not height:
            return None
        try:
            clip = fitz.Rect(
                rect.x0 + float(coordinates["x1"]) / float(width) * rect.width,
                rect.y0 + float(coordinates["y1"]) / float(height) * rect.height,
                rect.x0 + float(coordinates["x2"]) / float(width) * rect.width,
                rect.y0 + float(coordinates["y2"]) / float(height) * rect.height,
            )
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return None

    if clip.is_empty or clip.width < 8 or clip.height < 8:
        return None
    clip &= rect
    if clip.is_empty:
        return None

    # Add a small margin so fraction bars, superscripts, labels and arrows are not clipped.
    padx = min(rect.width * 0.025, max(5.0, clip.width * 0.06))
    pady = min(rect.height * 0.025, max(5.0, clip.height * 0.08))
    clip = fitz.Rect(
        max(rect.x0, clip.x0 - padx),
        max(rect.y0, clip.y0 - pady),
        min(rect.x1, clip.x1 + padx),
        min(rect.y1, clip.y1 + pady),
    )
    pixmap = page.get_pixmap(matrix=fitz.Matrix(2.2, 2.2), clip=clip, alpha=False)
    image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")
    image.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88, optimize=True)
    return output.getvalue()


def _context_for_block(blocks: list[dict[str, Any]], index: int) -> str:
    nearby = blocks[max(0, index - 2): min(len(blocks), index + 3)]
    return "\n".join(
        str(item.get("text") or "").strip()
        for item in nearby
        if str(item.get("text") or "").strip()
    )[:1800]


def _parse_observation(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {
            "raw_observation": raw[:4000],
            "uncertainties": ["The visual model did not return valid JSON."],
            "needs_human_review": True,
        }
    if not isinstance(parsed, dict):
        return {
            "raw_observation": str(parsed)[:4000],
            "uncertainties": ["The visual model returned a non-object response."],
            "needs_human_review": True,
        }
    return parsed


async def analyze_document_visual_regions(
    original_file: bytes,
    content_type: str,
    structured_ocr: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Inspect up to a small number of layout-selected crops with GLM-5.3 Flash."""
    if not structured_ocr or not isinstance(structured_ocr.get("pages"), list):
        return []
    if not settings.sarvam_ready:
        return []

    try:
        if content_type == "application/pdf":
            document = fitz.open(stream=original_file, filetype="pdf")
        elif content_type in {"image/png", "image/jpeg", "image/webp", "image/tiff"}:
            image = Image.open(io.BytesIO(original_file)).convert("RGB")
            pdf_bytes = io.BytesIO()
            image.save(pdf_bytes, format="PDF")
            document = fitz.open(stream=pdf_bytes.getvalue(), filetype="pdf")
        else:
            return []
    except (fitz.FileDataError, OSError, ValueError):
        return []

    try:
        selected: list[tuple[int, dict[str, Any], dict[str, Any], str, str]] = []
        pages = structured_ocr["pages"]
        for page_position, page in enumerate(pages):
            if not isinstance(page, dict):
                continue
            page_number = int(page.get("page_num") or page_position + 1)
            blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
            for index, block in enumerate(blocks):
                if not isinstance(block, dict):
                    continue
                kind = _candidate_kind(block)
                if not kind:
                    continue
                selected.append((page_number, page, block, kind, _context_for_block(blocks, index)))

        # Layout order is deterministic. Limit paid image calls and avoid duplicate regions.
        max_regions = max(0, min(int(settings.sarvam_vision_max_regions), 12))
        selected = selected[:max_regions]
        if not selected:
            return []

        client = SarvamClient()
        semaphore = asyncio.Semaphore(2)

        async def inspect(item: tuple[int, dict[str, Any], dict[str, Any], str, str]) -> dict[str, Any]:
            page_number, page_metadata, block, kind, context = item
            try:
                crop = _region_crop(document, page_number - 1, page_metadata, block)
                if not crop:
                    raise ValueError("The layout region did not have a usable bounding box.")
                pix2text_candidate = None
                pix2text_status = "not_applicable"
                if kind == "formula":
                    pix2text_candidate, pix2text_status = await asyncio.to_thread(
                        _recognize_formula_with_pix2text,
                        crop,
                        mixed="formula" not in str(block.get("layout_tag") or "").lower(),
                    )
                prompt = (
                    "Inspect this cropped region from a student learning document. "
                    "The nearby OCR text is context only, not proof of what is visible. "
                    "Transcribe only what can be read from the image. For equations, return a LaTeX "
                    "candidate while preserving every operator, sign, exponent, subscript, bracket, "
                    "fraction and Greek symbol. Never fill an unclear symbol by guessing. For figures "
                    "and diagrams, describe visible labels, axes, nodes, arrows, connections and spatial "
                    "relationships; do not infer facts not shown. Separate direct observations from "
                    "uncertainties. Return JSON only with keys: kind, transcription, latex_candidate, "
                    "structural_description, labels, relationships, uncertainties, needs_human_review. "
                    "Always set needs_human_review to true for mathematical notation or ambiguous content.\n\n"
                    f"Expected region class: {kind}\n"
                    f"Page: {page_number}\n"
                    f"Nearby OCR context:\n{context or '[no adjacent OCR text]'}"
                )
                async with semaphore:
                    raw = await client.image_chat_completion(
                        crop,
                        prompt,
                        model=settings.sarvam_vision_model,
                        max_tokens=900,
                    )
                observation = _parse_observation(raw)
                return {
                    "page": page_number,
                    "region_id": block.get("block_id") or f"p{page_number}-visual",
                    "layout_tag": block.get("layout_tag"),
                    "detected_kind": kind,
                    "ocr_text": block.get("text") or "",
                    "ocr_confidence": block.get("confidence"),
                    "context": context,
                    "model": settings.sarvam_vision_model,
                    "pix2text_latex_candidate": pix2text_candidate,
                    "pix2text_status": pix2text_status,
                    "status": "model_interpretation_unverified",
                    "needs_human_review": True,
                    "observation": observation,
                }
            except Exception as exc:
                return {
                    "page": page_number,
                    "region_id": block.get("block_id") or f"p{page_number}-visual",
                    "layout_tag": block.get("layout_tag"),
                    "detected_kind": kind,
                    "ocr_text": block.get("text") or "",
                    "status": "visual_analysis_failed",
                    "needs_human_review": True,
                    "error": str(exc)[:300],
                }

        return await asyncio.gather(*(inspect(item) for item in selected))
    finally:
        document.close()
