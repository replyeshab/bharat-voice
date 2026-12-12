"""Selective formula and figure analysis for document intelligence.

Sarvam Document AI supplies multilingual text, reading order and generic page
blocks. Optional Pix2Text adds DocLayout-YOLO layout detection and local MFD/MFR
formula candidates. Only detected formula/figure/table crops are then sent to
GLM-5.3 Flash. Model interpretations never overwrite source OCR or count as
verified equations.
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

MATH_SIGNAL = re.compile(
    r"(?:\\(?:frac|sqrt|sum|int|lim|begin)|[=<>≤≥≠≈∑∫√∞∂∇]|"
    r"[A-Za-z0-9)]\s*[_^][{A-Za-z0-9(])"
)
MATH_PAGE_WORDS = re.compile(
    r"\b(?:equation|formula|matrix|matrices|determinant|eigenvalue|"
    r"derivative|integral|theorem|proof|calculus|probability|vector|"
    r"gradient|summation|differential|algorithm|graph|diagram|figure)\b",
    re.IGNORECASE,
)
VISUAL_TAGS = (
    "formula", "equation", "math", "figure", "diagram", "chart", "graph",
    "image", "illustration", "picture", "photo", "photograph", "table",
)

_PIX2TEXT_LOCK = Lock()
_PIX2TEXT_ENGINE: Any = None
_PIX2TEXT_INITIALIZED = False
_PIX2TEXT_ERROR: str | None = None


def _load_pix2text_engine() -> Any:
    """Lazily load the optional local Pix2Text layout + formula engine once."""
    global _PIX2TEXT_ENGINE, _PIX2TEXT_INITIALIZED, _PIX2TEXT_ERROR
    with _PIX2TEXT_LOCK:
        if not settings.math_ocr_enabled:
            return None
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
                _PIX2TEXT_ERROR = (
                    "Pix2Text is not installed. Install the optional backend math-ocr extra."
                )
            except Exception as exc:
                _PIX2TEXT_ERROR = str(exc)[:240]
        return _PIX2TEXT_ENGINE


def _position_to_box(position: Any) -> list[float] | None:
    """Convert Pix2Text's 4x2 polygon into a plain axis-aligned box."""
    try:
        points = position.tolist() if hasattr(position, "tolist") else position
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        if not xs or not ys:
            return None
        return [min(xs), min(ys), max(xs), max(ys)]
    except (TypeError, ValueError, IndexError):
        return None


def _meta_formula_candidates(meta: Any, parent_box: list[float]) -> list[dict[str, Any]]:
    """Extract inline math boxes from Pix2Text's mixed text/formula result."""
    if not isinstance(meta, list):
        return []
    candidates: list[dict[str, Any]] = []
    for index, item in enumerate(meta):
        if not isinstance(item, dict) or str(item.get("type", "")).lower() not in {
            "isolated", "embedding"
        }:
            continue
        local_box = _position_to_box(item.get("position"))
        if not local_box:
            continue
        # Pix2Text adds a 30px safety margin around a text block before MFD.
        x0, y0, _, _ = parent_box
        mapped = [
            max(0.0, x0 + local_box[0] - 30.0),
            max(0.0, y0 + local_box[1] - 30.0),
            max(0.0, x0 + local_box[2] - 30.0),
            max(0.0, y0 + local_box[3] - 30.0),
        ]
        latex = str(item.get("text") or "").strip()
        if mapped[2] <= mapped[0] or mapped[3] <= mapped[1]:
            continue
        candidates.append({
            "layout_tag": "Formula",
            "bbox_pixels": mapped,
            "pix2text_latex_candidate": latex or None,
            "confidence": item.get("score"),
            "block_id": f"inline-formula-{index}",
        })
    return candidates


def _recognize_page_with_pix2text(image_bytes: bytes, page_number: int) -> list[dict[str, Any]]:
    """Run DocLayout-YOLO + MFD/MFR on one selected page in a worker thread."""
    engine = _load_pix2text_engine()
    if engine is None:
        return []
    with Image.open(io.BytesIO(image_bytes)) as opened:
        page_image = opened.convert("RGB")
    image_width, image_height = page_image.size
    with _PIX2TEXT_LOCK:
        page_result = engine.recognize_page(
            page_image,
            page_number=max(0, page_number - 1),
            resized_shape=1024,
            text_contain_formula=True,
            title_contain_formula=True,
            table_as_image=True,
        )

    candidates: list[dict[str, Any]] = []
    for index, element in enumerate(getattr(page_result, "elements", []) or []):
        raw_type = getattr(element, "type", "")
        type_name = str(getattr(raw_type, "name", raw_type)).upper()
        box = getattr(element, "box", None)
        try:
            x0, y0, x1, y1 = (float(value) for value in box)
        except (TypeError, ValueError):
            continue
        if x1 <= x0 or y1 <= y0:
            continue
        normalized = [
            max(0.0, min(1.0, x0 / image_width)),
            max(0.0, min(1.0, y0 / image_height)),
            max(0.0, min(1.0, x1 / image_width)),
            max(0.0, min(1.0, y1 / image_height)),
        ]
        meta = getattr(element, "meta", None)
        text = str(getattr(element, "text", "") or "").strip()
        confidence = getattr(element, "score", None)

        if "FORMULA" in type_name:
            formula = meta.get("text") if isinstance(meta, dict) else text
            candidates.append({
                "layout_tag": "Formula",
                "bbox_norm": normalized,
                "text": text,
                "pix2text_latex_candidate": str(formula).strip() if formula else None,
                "confidence": confidence if confidence is not None else (
                    meta.get("score") if isinstance(meta, dict) else None
                ),
                "block_id": f"p{page_number}-pix2text-formula-{index}",
                "detection_source": "Pix2Text DocLayout-YOLO + MFD/MFR",
            })
        elif any(token in type_name for token in ("FIGURE", "PICTURE", "IMAGE", "DIAGRAM")):
            candidates.append({
                "layout_tag": "Figure",
                "bbox_norm": normalized,
                "text": text,
                "confidence": confidence,
                "block_id": f"p{page_number}-pix2text-figure-{index}",
                "detection_source": "Pix2Text DocLayout-YOLO",
            })
        elif "TABLE" in type_name:
            candidates.append({
                "layout_tag": "Table",
                "bbox_norm": normalized,
                "text": text,
                "confidence": confidence,
                "block_id": f"p{page_number}-pix2text-table-{index}",
                "detection_source": "Pix2Text DocLayout-YOLO",
            })
        elif "TEXT" in type_name:
            # Mixed prose blocks can contain embedded or isolated formula detections.
            for inline in _meta_formula_candidates(meta, [x0, y0, x1, y1]):
                inline_box = inline.pop("bbox_pixels")
                inline["bbox_norm"] = [
                    max(0.0, min(1.0, inline_box[0] / image_width)),
                    max(0.0, min(1.0, inline_box[1] / image_height)),
                    max(0.0, min(1.0, inline_box[2] / image_width)),
                    max(0.0, min(1.0, inline_box[3] / image_height)),
                ]
                inline["block_id"] = f"p{page_number}-{inline['block_id']}"
                inline["detection_source"] = "Pix2Text MFD/MFR inline formula"
                candidates.append(inline)
    return candidates


def _recognize_formula_with_pix2text(
    image_bytes: bytes,
    *,
    mixed: bool,
) -> tuple[str | None, str]:
    """Fallback MFR for a crop found by Sarvam layout or OCR heuristics."""
    engine = _load_pix2text_engine()
    if engine is None:
        return None, "disabled_or_unavailable"
    try:
        with Image.open(io.BytesIO(image_bytes)) as opened:
            crop = opened.convert("RGB")
        with _PIX2TEXT_LOCK:
            result = (
                engine.recognize_text_formula(crop, return_text=True)
                if mixed
                else engine.recognize_formula(crop, return_text=True)
            )
        if isinstance(result, str) and result.strip():
            return result.strip(), "candidate_returned"
        if isinstance(result, list):
            rendered = "\n".join(
                str(item).strip() for item in result if str(item).strip()
            )
            if rendered:
                return rendered, "candidate_returned"
        return None, "no_candidate"
    except Exception as exc:
        return None, f"failed: {str(exc)[:180]}"


def _candidate_kind(block: dict[str, Any]) -> str | None:
    tag = str(block.get("layout_tag") or "").lower()
    text = str(block.get("text") or "")
    if any(token in tag for token in ("handwriting", "handwritten", "cursive", "ink")):
        return "handwriting"
    if any(token in tag for token in ("figure", "diagram", "chart", "graph", "image", "illustration", "picture", "photo", "photograph")):
        return "figure"
    if any(token in tag for token in ("formula", "equation", "math")):
        return "formula"
    if "table" in tag:
        return "table"
    if MATH_SIGNAL.search(text):
        return "formula"
    confidence = block.get("confidence")
    if isinstance(confidence, (int, float)) and confidence < 0.72 and len(text.strip()) >= 4:
        return "handwriting" if confidence < 0.48 else "low_confidence_region"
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


def _page_layout_score(
    text: str,
    page: fitz.Page,
    blocks: list[dict[str, Any]],
) -> int:
    score = 0
    if MATH_PAGE_WORDS.search(text):
        score += 6
    if MATH_SIGNAL.search(text):
        score += 5
    if any("table" in str(block.get("layout_tag") or "").lower() for block in blocks):
        score += 2
    try:
        if page.get_images(full=True):
            score += 3
    except (RuntimeError, ValueError):
        pass
    try:
        if len(page.get_drawings()) >= 12:
            score += 2
    except (RuntimeError, ValueError):
        pass
    return score


def _boxes_overlap(left: list[float], right: list[float]) -> float:
    x1 = max(left[0], right[0])
    y1 = max(left[1], right[1])
    x2 = min(left[2], right[2])
    y2 = min(left[3], right[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    left_area = max(0.0, left[2] - left[0]) * max(0.0, left[3] - left[1])
    right_area = max(0.0, right[2] - right[0]) * max(0.0, right[3] - right[1])
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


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
    """Detect and inspect a bounded set of formula, table and visual regions."""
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
        pages = structured_ocr["pages"]
        selected: list[tuple[int, dict[str, Any], dict[str, Any], str, str]] = []
        for page_position, page_metadata in enumerate(pages):
            if not isinstance(page_metadata, dict):
                continue
            page_number = int(page_metadata.get("page_num") or page_position + 1)
            blocks = page_metadata.get("blocks") if isinstance(page_metadata.get("blocks"), list) else []
            page_text = "\n".join(
                str(block.get("text") or "") for block in blocks if isinstance(block, dict)
            )
            for index, block in enumerate(blocks):
                if not isinstance(block, dict):
                    continue
                kind = _candidate_kind(block)
                if kind:
                    enriched = dict(block)
                    enriched.setdefault("detection_source", "Sarvam Document AI layout/OCR")
                    selected.append((page_number, page_metadata, enriched, kind, _context_for_block(blocks, index)))

        # Native PDF geometry can find embedded figures and vector diagrams
        # without loading any additional ML model.
        for page_position, page_metadata in enumerate(pages):
            if not isinstance(page_metadata, dict) or page_position >= document.page_count:
                continue
            page_number = int(page_metadata.get("page_num") or page_position + 1)
            if page_number < 1 or page_number > document.page_count:
                continue
            source_page = document.load_page(page_number - 1)
            blocks = page_metadata.get("blocks") if isinstance(page_metadata.get("blocks"), list) else []
            page_text = "\n".join(
                str(block.get("text") or "") for block in blocks if isinstance(block, dict)
            )[:1800]
            seen_xrefs: set[int] = set()
            has_full_page_scan = False
            try:
                for image_info in source_page.get_images(full=True):
                    xref = int(image_info[0])
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    for image_rect in source_page.get_image_rects(xref):
                        clipped = image_rect & source_page.rect
                        area_ratio = (clipped.width * clipped.height) / max(
                            1.0, source_page.rect.width * source_page.rect.height
                        )
                        # Ignore tiny logos/icons. A full-page scan is routed below
                        # only when the OCR text suggests STEM or visual content.
                        if area_ratio < 0.025:
                            continue
                        if area_ratio > 0.88:
                            has_full_page_scan = True
                            continue
                        selected.append((
                            page_number,
                            page_metadata,
                            {
                                "block_id": f"p{page_number}-embedded-image-{xref}",
                                "layout_tag": "Figure",
                                "bbox_norm": [
                                    (clipped.x0 - source_page.rect.x0) / source_page.rect.width,
                                    (clipped.y0 - source_page.rect.y0) / source_page.rect.height,
                                    (clipped.x1 - source_page.rect.x0) / source_page.rect.width,
                                    (clipped.y1 - source_page.rect.y0) / source_page.rect.height,
                                ],
                                "confidence": None,
                                "detection_source": "PyMuPDF embedded image geometry",
                            },
                            "figure",
                            page_text,
                        ))
            except (RuntimeError, ValueError):
                pass

            if has_full_page_scan and (
                MATH_PAGE_WORDS.search(page_text)
                or MATH_SIGNAL.search(page_text)
                or any(
                    "table" in str(block.get("layout_tag") or "").lower()
                    for block in blocks
                    if isinstance(block, dict)
                )
            ):
                selected.append((
                    page_number,
                    page_metadata,
                    {
                        "block_id": f"p{page_number}-scanned-page-content",
                        "layout_tag": "Mixed Page",
                        "bbox_norm": [0.0, 0.0, 1.0, 1.0],
                        "confidence": None,
                        "detection_source": "Full-page scan with STEM/visual OCR signals",
                    },
                    "mixed_page",
                    page_text,
                ))

            try:
                drawings = source_page.get_drawings()
                drawing_rects = [
                    drawing.get("rect")
                    for drawing in drawings
                    if isinstance(drawing.get("rect"), fitz.Rect)
                    and not drawing["rect"].is_empty
                ]
                if len(drawing_rects) >= 12:
                    combined = drawing_rects[0]
                    for drawing_rect in drawing_rects[1:]:
                        combined |= drawing_rect
                    combined &= source_page.rect
                    area_ratio = (combined.width * combined.height) / max(
                        1.0, source_page.rect.width * source_page.rect.height
                    )
                    if 0.015 <= area_ratio <= 0.88:
                        selected.append((
                            page_number,
                            page_metadata,
                            {
                                "block_id": f"p{page_number}-vector-diagram",
                                "layout_tag": "Diagram",
                                "bbox_norm": [
                                    (combined.x0 - source_page.rect.x0) / source_page.rect.width,
                                    (combined.y0 - source_page.rect.y0) / source_page.rect.height,
                                    (combined.x1 - source_page.rect.x0) / source_page.rect.width,
                                    (combined.y1 - source_page.rect.y0) / source_page.rect.height,
                                ],
                                "confidence": None,
                                "detection_source": "PyMuPDF vector drawing geometry",
                            },
                            "figure",
                            page_text,
                        ))
            except (RuntimeError, ValueError):
                pass

        # Pix2Text's optional DocLayout-YOLO pass sees figures and equations even
        # when generic Document AI blocks only say "paragraph".
        local_pages_analyzed = 0
        local_layout_warning = None
        if settings.math_ocr_enabled:
            page_candidates: list[tuple[int, int, dict[str, Any], str]] = []
            for page_position, page_metadata in enumerate(pages):
                if not isinstance(page_metadata, dict):
                    continue
                page_number = int(page_metadata.get("page_num") or page_position + 1)
                if page_number < 1 or page_number > document.page_count:
                    continue
                page = document.load_page(page_number - 1)
                blocks = page_metadata.get("blocks") if isinstance(page_metadata.get("blocks"), list) else []
                page_text = "\n".join(
                    str(block.get("text") or "") for block in blocks if isinstance(block, dict)
                )
                score = _page_layout_score(page_text, page, blocks)
                if score:
                    page_candidates.append((score, page_number, page_metadata, page_text))

            page_candidates.sort(key=lambda item: (-item[0], item[1]))
            max_pages = max(0, min(int(settings.math_ocr_max_pages), 20))
            for _, page_number, page_metadata, page_text in page_candidates[:max_pages]:
                try:
                    source_page = document.load_page(page_number - 1)
                    pixmap = source_page.get_pixmap(matrix=fitz.Matrix(1.8, 1.8), alpha=False)
                    image_bytes = pixmap.tobytes("png")
                    local_blocks = await asyncio.to_thread(
                        _recognize_page_with_pix2text,
                        image_bytes,
                        page_number,
                    )
                    local_pages_analyzed += 1
                    for local_index, local_block in enumerate(local_blocks):
                        kind = _candidate_kind(local_block)
                        if not kind:
                            continue
                        context = page_text[:1800]
                        candidate = (
                            page_number,
                            page_metadata,
                            local_block,
                            kind,
                            context,
                        )
                        # Prefer the dedicated local box when it substantially overlaps
                        # a generic provider/heuristic box of the same content type.
                        local_bbox = local_block.get("bbox_norm")
                        duplicate = False
                        if isinstance(local_bbox, list) and len(local_bbox) == 4:
                            for old_index, old in enumerate(selected):
                                old_page, _, old_block, old_kind, _ = old
                                old_bbox = old_block.get("bbox_norm")
                                if (
                                    old_page == page_number
                                    and old_kind == kind
                                    and isinstance(old_bbox, list)
                                    and len(old_bbox) == 4
                                    and _boxes_overlap(local_bbox, old_bbox) >= 0.45
                                ):
                                    if old_block.get("detection_source", "").startswith("Pix2Text"):
                                        duplicate = True
                                    else:
                                        selected[old_index] = candidate
                                    break
                        if not duplicate:
                            selected.append(candidate)
                except Exception as exc:
                    local_layout_warning = str(exc)[:240]

        if content_type in {"image/png", "image/jpeg", "image/webp", "image/tiff"} and not selected:
            page_metadata = pages[0] if pages and isinstance(pages[0], dict) else {}
            page_number = int(page_metadata.get("page_num") or 1)
            page_blocks = page_metadata.get("blocks") if isinstance(page_metadata.get("blocks"), list) else []
            selected.append((
                page_number,
                page_metadata,
                {
                    "block_id": f"p{page_number}-whole-image",
                    "layout_tag": "Image",
                    "bbox_norm": [0.0, 0.0, 1.0, 1.0],
                    "confidence": None,
                    "detection_source": "Single-image visual fallback",
                },
                "figure",
                _context_for_block(page_blocks, 0) if page_blocks else "",
            ))

        priority = {"formula": 0, "handwriting": 1, "mixed_page": 2, "figure": 3, "table": 4, "low_confidence_region": 5}
        selected.sort(
            key=lambda item: (
                priority.get(item[3], 4),
                0 if str(item[2].get("detection_source", "")).startswith("Pix2Text") else 1,
                -float(item[2].get("confidence") or 0),
                item[0],
            )
        )
        max_regions = max(0, min(int(settings.sarvam_vision_max_regions), 12))
        selected = selected[:max_regions]
        if settings.math_ocr_enabled and _PIX2TEXT_ENGINE is None and _PIX2TEXT_ERROR:
            local_layout_warning = local_layout_warning or _PIX2TEXT_ERROR

        if not selected:
            return [{
                "status": "layout_analysis_status",
                "local_layout_pages_analyzed": local_pages_analyzed,
                "local_layout_enabled": bool(settings.math_ocr_enabled),
                "regions_sent_to_vision": 0,
                "warning": local_layout_warning,
            }] if settings.math_ocr_enabled or local_layout_warning else []

        client = SarvamClient()
        semaphore = asyncio.Semaphore(2)

        async def inspect(
            item: tuple[int, dict[str, Any], dict[str, Any], str, str]
        ) -> dict[str, Any]:
            page_number, page_metadata, block, kind, context = item
            try:
                crop = _region_crop(document, page_number - 1, page_metadata, block)
                if not crop:
                    raise ValueError("The detected region did not have a usable bounding box.")
                pix2text_candidate = block.get("pix2text_latex_candidate")
                pix2text_status = "candidate_returned" if pix2text_candidate else "not_available"
                if kind == "formula" and not pix2text_candidate and settings.math_ocr_enabled:
                    pix2text_candidate, pix2text_status = await asyncio.to_thread(
                        _recognize_formula_with_pix2text,
                        crop,
                        mixed="formula" not in str(block.get("layout_tag") or "").lower(),
                    )
                prompt = (
                    "Inspect this cropped region from a student learning document. "
                    "The nearby OCR text and any local LaTeX candidate are context only, not ground truth. "
                    "Transcribe only what can be read from the image. For handwriting, preserve the "
                    "writer's line breaks, spelling, punctuation, symbols, abbreviations and crossed-out "
                    "or unreadable spans; do not silently normalize spelling or infer missing words. "
                    "Return a literal transcription and isolate uncertain spans as [unclear] with an "
                    "explanation in uncertainties. Do not claim a writer identity or infer personal traits. "
                    "For equations, return a LaTeX candidate while preserving every operator, sign, exponent, "
                    "subscript, bracket, fraction and Greek symbol. Never fill an unclear symbol by guessing. "
                    "For figures and diagrams, describe visible labels, axes, nodes, arrows, connections and "
                    "spatial relationships; do not infer facts not shown. For tables, preserve row and column "
                    "order, labels, units and empty cells. Separate direct observations from uncertainties. "
                    "Return JSON only with keys: kind, transcription, latex_candidate, structural_description, "
                    "labels, relationships, uncertainties, needs_human_review. Always set needs_human_review "
                    "to true for handwriting, mathematical notation or ambiguous content.\\n\\n"
                    f"Expected region class: {kind}\\n"
                    f"Page: {page_number}\\n"
                    f"Nearby OCR context:\\n{context or '[no adjacent OCR text]'}\\n"
                    f"Independent Pix2Text LaTeX candidate (may be wrong): {pix2text_candidate or '[not available]'}"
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
                    "detection_source": block.get("detection_source", "Sarvam Document AI"),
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
                    "detection_source": block.get("detection_source", "Sarvam Document AI"),
                    "ocr_text": block.get("text") or "",
                    "status": "visual_analysis_failed",
                    "needs_human_review": True,
                    "error": str(exc)[:300],
                }

        results = await asyncio.gather(*(inspect(item) for item in selected))
        results.append({
            "status": "layout_analysis_status",
            "local_layout_pages_analyzed": local_pages_analyzed,
            "local_layout_enabled": bool(settings.math_ocr_enabled),
            "regions_sent_to_vision": len(selected),
            "warning": local_layout_warning,
        })
        return results
    finally:
        document.close()
