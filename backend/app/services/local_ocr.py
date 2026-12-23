"""Mandatory local multimodal document OCR plus legacy offline OCR utilities.

The production async path delegates to PaddleOCR-VL 1.8 and required local visual
understanding. The synchronous Tesseract/TrOCR/Pix2Text helpers remain only as
legacy utilities and are not a successful fallback for production document jobs.
No document is sent to a hosted OCR inference API.
"""
from __future__ import annotations

import asyncio
import io
import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

import fitz
import pytesseract
from PIL import Image, ImageEnhance, ImageOps
from pytesseract import Output

from app.core.config import settings
from app.services.image_documents import SUPPORTED_IMAGE_TYPES, image_document_to_pdf
from app.services.newspaper_intelligence import build_newspaper_structure
from app.services.ocr_verification import mark_blocks_unverified
from app.services.local_document_parser import extract_document_with_paddleocr_vl
from app.services.local_math_ocr import recognize_formula_candidates
from app.services.local_visual_understanding import (
    describe_visual_regions_sync,
    prepare_local_vision_model_path,
)

TESSERACT_LANGUAGES = {
    "en": "eng",
    "hi": "hin+eng",
    "bn": "ben+eng",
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
    # Languages without a dedicated installed traineddata package use an
    # explicitly labelled script-compatible baseline, never a quality claim.
    "as": "ben+eng",
    "ne": "hin+eng",
    "kha": "eng",
    "grt": "eng",
    "gon": "hin+eng",
    "unr": "hin+eng",
    "trp": "ben+eng",
}
pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

MAX_PAGES = 30
RENDER_DPI = 300
LOW_CONFIDENCE_THRESHOLD = 0.58
MAX_REVIEW_REGIONS = 80
MAX_LOCAL_HANDWRITING_CANDIDATES = 8
_HANDWRITING_LOCK = threading.Lock()
_HANDWRITING_PROCESSOR: Any = None
_HANDWRITING_MODEL: Any = None
_HANDWRITING_LOAD_ATTEMPTED = False
_HANDWRITING_LOAD_ERROR: str | None = None
_HANDWRITING_MODEL_PATH_OVERRIDE: str | None = None


class LocalOCRError(RuntimeError):
    """Raised when local OCR cannot process a document safely."""


def _normalise_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value or "")
    value = value.replace("\x00", "").replace("\u00ad", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+\n", "\n", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _tesseract_language(source_language: str) -> str:
    code = (source_language or "en").strip().lower().replace("_", "-").split("-", 1)[0]
    try:
        return TESSERACT_LANGUAGES[code]
    except KeyError as exc:
        raise LocalOCRError(
            f"Local OCR does not have an installed language mapping for '{code}'. "
            "Choose a language listed by the local OCR capability endpoint."
        ) from exc


def _usable_text(value: str) -> bool:
    return sum(char.isalnum() for char in value) >= 24


def _resolve_tesseract_language(image: Image.Image, source_language: str) -> tuple[str, str | None]:
    """Resolve a Tesseract model from an explicit language or local script detection."""
    normalized = (source_language or "auto").strip().lower()
    if normalized not in {"", "auto", "unknown"}:
        return _tesseract_language(normalized), None

    script_to_model = {
        "Latin": "eng",
        # These scripts are shared by multiple languages. Load the locally installed
        # script-compatible packs together and keep language identification separate.
        "Devanagari": "hin+mar+san+eng",
        "Bengali": "ben+eng",
        "Gujarati": "guj+eng",
        "Gurmukhi": "pan+eng",
        "Oriya": "ori+eng",
        "Tamil": "tam+eng",
        "Telugu": "tel+eng",
        "Kannada": "kan+eng",
        "Malayalam": "mal+eng",
        "Arabic": "urd+eng",
    }
    try:
        osd = pytesseract.image_to_osd(image, output_type=Output.DICT)
        script = str(osd.get("script") or "").strip()
    except (pytesseract.TesseractError, pytesseract.TesseractNotFoundError, OSError) as exc:
        raise LocalOCRError(
            "Automatic script detection could not read this page. Choose the source language "
            "manually or upload a sharper, upright scan."
        ) from exc
    model = script_to_model.get(script)
    if not model:
        raise LocalOCRError(
            f"Automatic OCR does not yet have a local model for the detected script '{script}'. "
            "Choose a supported source language or use a clearer scan."
        )
    return model, script


def detect_script_language(value: str) -> str | None:
    """Return a conservative script hint, not a verified language identification."""
    counts = {
        "bn": 0, "gu": 0, "pa": 0, "hi": 0, "ta": 0,
        "te": 0, "kn": 0, "ml": 0, "or": 0, "ur": 0,
    }
    latin = 0
    letters = 0
    ranges = {
        "bn": (0x0980, 0x09FF), "pa": (0x0A00, 0x0A7F),
        "gu": (0x0A80, 0x0AFF), "hi": (0x0900, 0x097F),
        "or": (0x0B00, 0x0B7F), "ta": (0x0B80, 0x0BFF),
        "te": (0x0C00, 0x0C7F), "kn": (0x0C80, 0x0CFF),
        "ml": (0x0D00, 0x0D7F), "ur": (0x0600, 0x06FF),
    }
    for char in value or "":
        if not char.isalpha():
            continue
        letters += 1
        point = ord(char)
        matched = False
        for code, (start, end) in ranges.items():
            if start <= point <= end:
                counts[code] += 1
                matched = True
                break
        if not matched and ("A" <= char <= "Z" or "a" <= char <= "z"):
            latin += 1
    if letters < 20:
        return None
    code, count = max(counts.items(), key=lambda item: item[1])
    # Devanagari and Arabic-derived script blocks are shared by several languages.
    # Script identification cannot safely decide Hindi/Marathi/Nepali or Urdu/Kashmiri.
    if code in {"hi", "ur"}:
        return None
    if count / letters >= 0.60:
        return code
    if latin / letters >= 0.80:
        return "en"
    return None


def _render_page(page: fitz.Page) -> Image.Image:
    pixmap = page.get_pixmap(
        matrix=fitz.Matrix(settings.ocr_render_dpi / 72, settings.ocr_render_dpi / 72),
        colorspace=fitz.csRGB,
        alpha=False,
    )
    image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")
    image = ImageOps.autocontrast(ImageOps.grayscale(image))
    image = ImageEnhance.Contrast(image).enhance(1.12)
    return image


def _native_pdf_blocks(page: fitz.Page) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    page_rect = page.rect
    order = 0
    try:
        payload = page.get_text("dict", sort=True)
    except (RuntimeError, ValueError):
        return blocks
    for block in payload.get("blocks", []):
        if not isinstance(block, dict) or not isinstance(block.get("lines"), list):
            continue
        for line in block["lines"]:
            if not isinstance(line, dict):
                continue
            text = "".join(
                span.get("text", "")
                for span in line.get("spans", [])
                if isinstance(span, dict)
            ).strip()
            bbox = line.get("bbox")
            if not text or not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                continue
            x0, y0, x1, y1 = [float(value) for value in bbox]
            blocks.append({
                "block_id": f"native-line-{order}",
                "text": text,
                "layout_tag": "Text",
                "reading_order": order,
                "coordinates": {"x1": x0, "y1": y0, "x2": x1, "y2": y1},
                "bbox_norm": [
                    max(0.0, min(1.0, x0 / max(page_rect.width, 1.0))),
                    max(0.0, min(1.0, y0 / max(page_rect.height, 1.0))),
                    max(0.0, min(1.0, x1 / max(page_rect.width, 1.0))),
                    max(0.0, min(1.0, y1 / max(page_rect.height, 1.0))),
                ],
                "confidence": 1.0,
                "confidence_source": "embedded_pdf_text_layer",
                "needs_human_review": False,
            })
            order += 1
    return blocks


def _load_handwriting_model() -> tuple[Any, Any] | None:
    global _HANDWRITING_PROCESSOR, _HANDWRITING_MODEL
    global _HANDWRITING_LOAD_ATTEMPTED, _HANDWRITING_LOAD_ERROR
    model_path = str(
        _HANDWRITING_MODEL_PATH_OVERRIDE
        or getattr(settings, "handwriting_ocr_model_path", "")
        or ""
    ).strip()
    if not bool(getattr(settings, "handwriting_ocr_enabled", False)) or not model_path:
        return None
    with _HANDWRITING_LOCK:
        if not _HANDWRITING_LOAD_ATTEMPTED:
            _HANDWRITING_LOAD_ATTEMPTED = True
            try:
                from transformers import TrOCRProcessor, VisionEncoderDecoderModel

                local_path = Path(model_path).expanduser()
                if not local_path.exists():
                    raise FileNotFoundError("The configured local handwriting model path does not exist.")
                _HANDWRITING_PROCESSOR = TrOCRProcessor.from_pretrained(
                    str(local_path), local_files_only=True
                )
                _HANDWRITING_MODEL = VisionEncoderDecoderModel.from_pretrained(
                    str(local_path), local_files_only=True
                )
                _HANDWRITING_MODEL.eval()
            except Exception as exc:
                _HANDWRITING_LOAD_ERROR = f"{type(exc).__name__}: {str(exc)[:180]}"
                _HANDWRITING_PROCESSOR = None
                _HANDWRITING_MODEL = None
        if _HANDWRITING_PROCESSOR is None or _HANDWRITING_MODEL is None:
            return None
        return _HANDWRITING_PROCESSOR, _HANDWRITING_MODEL


def _handwriting_candidate(image: Image.Image, bbox: tuple[int, int, int, int]) -> str | None:
    loaded = _load_handwriting_model()
    if loaded is None:
        return None
    processor, model = loaded
    x0, y0, x1, y1 = bbox
    pad_x = max(8, int((x1 - x0) * 0.04))
    pad_y = max(6, int((y1 - y0) * 0.12))
    crop = image.crop((
        max(0, x0 - pad_x),
        max(0, y0 - pad_y),
        min(image.width, x1 + pad_x),
        min(image.height, y1 + pad_y),
    )).convert("RGB")
    try:
        import torch

        with torch.inference_mode():
            pixel_values = processor(images=crop, return_tensors="pt").pixel_values
            generated = model.generate(pixel_values, max_new_tokens=128)
        candidate = processor.batch_decode(generated, skip_special_tokens=True)[0]
        candidate = _normalise_text(candidate)
        return candidate[:1200] or None
    except Exception:
        return None


def _tesseract_blocks(
    image: Image.Image,
    source_language: str,
    page_number: int,
    max_handwriting_candidates: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    lang, detected_script = _resolve_tesseract_language(image, source_language)
    normalized_source_language = (source_language or "auto").lower().replace("_", "-").split("-", 1)[0]
    handwriting_candidate_eligible = (
        normalized_source_language == "en"
        or normalized_source_language in {"", "auto", "unknown"} and detected_script == "Latin"
    )
    try:
        data = pytesseract.image_to_data(
            image,
            lang=lang,
            config="--oem 1 --psm 3",
            output_type=Output.DICT,
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise LocalOCRError(
            "Local OCR is unavailable: install the Tesseract binary in the backend runtime."
        ) from exc
    except pytesseract.TesseractError as exc:
        # A missing language pack should not silently fall back to an unrelated script.
        raise LocalOCRError(
            f"Local OCR language data is unavailable for '{source_language}'. Install its Tesseract language pack."
        ) from exc

    grouped: dict[tuple[int, int, int], list[int]] = {}
    for index, raw_text in enumerate(data.get("text", [])):
        word = str(raw_text or "").strip()
        try:
            confidence = float(data["conf"][index])
        except (KeyError, TypeError, ValueError):
            confidence = -1
        if not word or confidence < 0:
            continue
        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        grouped.setdefault(key, []).append(index)

    lines: list[dict[str, Any]] = []
    review_regions: list[dict[str, Any]] = []
    for order, indices in enumerate(grouped.values()):
        words = [str(data["text"][index]).strip() for index in indices]
        text = _normalise_text(" ".join(word for word in words if word))
        if not text:
            continue
        confidences = []
        boxes = []
        for index in indices:
            try:
                value = float(data["conf"][index])
                if value >= 0:
                    confidences.append(value / 100.0)
                left = int(data["left"][index])
                top = int(data["top"][index])
                width = int(data["width"][index])
                height = int(data["height"][index])
                boxes.append((left, top, left + width, top + height))
            except (TypeError, ValueError, KeyError):
                continue
        if not boxes:
            continue
        x0 = min(box[0] for box in boxes)
        y0 = min(box[1] for box in boxes)
        x1 = max(box[2] for box in boxes)
        y1 = max(box[3] for box in boxes)
        confidence = sum(confidences) / len(confidences) if confidences else 0.0
        normalized_box = [
            x0 / max(image.width, 1),
            y0 / max(image.height, 1),
            x1 / max(image.width, 1),
            y1 / max(image.height, 1),
        ]
        block: dict[str, Any] = {
            "block_id": f"p{page_number}-line-{order}",
            "text": text,
            "layout_tag": "Text",
            "reading_order": order,
            "coordinates": {"x1": x0, "y1": y0, "x2": x1, "y2": y1},
            "bbox_norm": normalized_box,
            "confidence": round(confidence, 4),
            "confidence_source": "tesseract_word_confidence",
            "needs_human_review": confidence < LOW_CONFIDENCE_THRESHOLD,
        }
        if confidence < LOW_CONFIDENCE_THRESHOLD:
            candidate = None
            if (
                handwriting_candidate_eligible
                and sum(bool(item.get("candidate_transcription")) for item in review_regions)
                    < max_handwriting_candidates
            ):
                candidate = _handwriting_candidate(image, (x0, y0, x1, y1))
            block["handwriting_transcription_candidate"] = candidate
            block["candidate_status"] = "unverified" if candidate else "not_available"
            review_regions.append({
                "page": page_number,
                "region_id": block["block_id"],
                "detected_kind": "low_confidence_text",
                "candidate_type": "local_handwriting_transcription" if candidate else None,
                "ocr_text": text,
                "ocr_confidence": round(confidence, 4),
                "candidate_transcription": candidate,
                "status": "candidate_unverified" if candidate else "needs_human_review",
            })
        lines.append(block)
    lines.sort(key=lambda item: (
        item["coordinates"]["y1"],
        item["coordinates"]["x1"],
    ))
    for order, block in enumerate(lines):
        block["reading_order"] = order
    return lines, review_regions


def _native_pdf_tables(page: fitz.Page, page_number: int) -> list[dict[str, Any]]:
    """Extract native PDF table geometry and cell text without a hosted table service."""
    output: list[dict[str, Any]] = []
    finder = getattr(page, "find_tables", None)
    if not callable(finder):
        return output
    try:
        tables = finder().tables
    except Exception:
        return output

    for index, table in enumerate(tables[:12]):
        try:
            rows = table.extract()
            bbox = [float(value) for value in table.bbox]
        except Exception:
            continue
        if not rows or len(bbox) != 4:
            continue
        normalized_rows = [
            [re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row]
            for row in rows
        ]
        nonempty_rows = [row for row in normalized_rows if any(row)]
        if len(nonempty_rows) < 2:
            continue
        output.append({
            "page": page_number,
            "table_id": f"p{page_number}-table-{index + 1}",
            "bbox": bbox,
            "rows": nonempty_rows[:100],
            "columns": max((len(row) for row in nonempty_rows), default=0),
            "status": "native_pdf_table_extracted",
            "needs_human_review": True,
            "note": "Cell text and table geometry were extracted locally; verify merged cells and reading order against the original PDF.",
        })
    return output


def _visual_review_regions(page: fitz.Page, page_number: int) -> list[dict[str, Any]]:
    """Identify substantial embedded images and vector-heavy regions for visual review."""
    regions: list[dict[str, Any]] = []
    page_area = max(float(page.rect.width * page.rect.height), 1.0)
    try:
        for image_index, image_info in enumerate(page.get_images(full=True)):
            xref = int(image_info[0])
            for rect_index, rect in enumerate(page.get_image_rects(xref)):
                area_ratio = max(0.0, float(rect.width * rect.height)) / page_area
                if area_ratio < 0.025:
                    continue
                regions.append({
                    "page": page_number,
                    "region_id": f"p{page_number}-embedded-image-{image_index}-{rect_index}",
                    "detected_kind": "embedded_image_or_diagram",
                    "bbox_norm": [
                        max(0.0, min(1.0, rect.x0 / max(page.rect.width, 1.0))),
                        max(0.0, min(1.0, rect.y0 / max(page.rect.height, 1.0))),
                        max(0.0, min(1.0, rect.x1 / max(page.rect.width, 1.0))),
                        max(0.0, min(1.0, rect.y1 / max(page.rect.height, 1.0))),
                    ],
                    "area_ratio": round(area_ratio, 4),
                    "status": "needs_visual_review",
                    "needs_human_review": True,
                    "note": "The original visual is retained in the source PDF; no caption or diagram meaning has been inferred.",
                })
                if len(regions) >= 20:
                    return regions
    except (RuntimeError, ValueError):
        pass

    # Vector diagrams and plots in born-digital PDFs may not appear in get_images().
    try:
        drawings = page.get_drawings()
        if len(drawings) >= 12:
            rects = [
                drawing.get("rect")
                for drawing in drawings
                if drawing.get("rect") is not None
            ]
            if rects:
                bounds = fitz.Rect(rects[0])
                for rect in rects[1:]:
                    bounds.include_rect(rect)
                vector_area = max(0.0, float(bounds.width * bounds.height))
                area_ratio = vector_area / page_area
                if area_ratio >= 0.04:
                    regions.append({
                        "page": page_number,
                        "region_id": f"p{page_number}-vector-graphic",
                        "detected_kind": "vector_graphic_or_diagram",
                        "bbox_norm": [
                            max(0.0, min(1.0, bounds.x0 / max(page.rect.width, 1.0))),
                            max(0.0, min(1.0, bounds.y0 / max(page.rect.height, 1.0))),
                            max(0.0, min(1.0, bounds.x1 / max(page.rect.width, 1.0))),
                            max(0.0, min(1.0, bounds.y1 / max(page.rect.height, 1.0))),
                        ],
                        "area_ratio": round(area_ratio, 4),
                        "primitive_count": len(drawings),
                        "status": "needs_visual_review",
                        "needs_human_review": True,
                        "note": "A large vector-graphic region was detected. No visual meaning or relationship has been inferred.",
                    })
    except (RuntimeError, ValueError, TypeError):
        pass
    return regions


def _extract_document_sync(
    content: bytes,
    filename: str,
    content_type: str,
    source_language: str,
    math_model_path: Path | None = None,
    visual_model_path: Path | None = None,
    optional_model_status: dict[str, str] | None = None,
) -> dict[str, Any]:
    if not content:
        raise LocalOCRError("The uploaded document is empty.")
    if content_type == "application/pdf":
        pdf_bytes = content
    elif content_type in SUPPORTED_IMAGE_TYPES:
        try:
            pdf_bytes = image_document_to_pdf(content, content_type)
        except ValueError as exc:
            raise LocalOCRError(str(exc)) from exc
    else:
        raise LocalOCRError("Local OCR accepts PDF and common raster image formats.")

    try:
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise LocalOCRError("The PDF could not be opened for local OCR.") from exc

    try:
        if document.page_count < 1:
            raise LocalOCRError("The document contains no pages.")
        max_pages = max(1, min(int(settings.ocr_max_pages), MAX_PAGES))
        if document.page_count > max_pages:
            raise LocalOCRError(f"Local OCR is limited to {max_pages} pages per upload on this deployment.")
        pages: list[dict[str, Any]] = []
        text_pages: list[str] = []
        review_regions: list[dict[str, Any]] = []
        formula_candidates: list[dict[str, Any]] = []
        visual_regions: list[dict[str, Any]] = []
        handwriting_candidates_used = 0
        visual_candidates_used = 0
        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            page_number = page_index + 1
            native_blocks = _native_pdf_blocks(page) if content_type == "application/pdf" else []
            native_tables = (
                _native_pdf_tables(page, page_number)
                if content_type == "application/pdf" else []
            )
            native_text = _normalise_text("\n".join(item["text"] for item in native_blocks))
            image: Image.Image | None = None
            if _usable_text(native_text):
                blocks = native_blocks
                extraction_method = "embedded_pdf_text"
            else:
                image = _render_page(page)
                remaining_candidates = max(
                    0, MAX_LOCAL_HANDWRITING_CANDIDATES - handwriting_candidates_used
                )
                blocks, review = _tesseract_blocks(
                    image,
                    source_language,
                    page_number,
                    max_handwriting_candidates=remaining_candidates,
                )
                handwriting_candidates_used += sum(
                    bool(item.get("candidate_transcription")) for item in review
                )
                review_regions.extend(review)
                extraction_method = "tesseract_local"

            # Math recognition is opt-in and local-only. Searchable PDF pages are
            # rendered only when this optional candidate recognizer is enabled.
            if math_model_path is not None and page_index < max(
                0, int(settings.math_ocr_max_pages or 0)
            ):
                if image is None:
                    image = _render_page(page)
                try:
                    page_formulas = recognize_formula_candidates(
                        image, blocks, page_number, math_model_path
                    )
                    formula_candidates.extend(page_formulas)
                    review_regions.extend(page_formulas)
                except Exception as exc:
                    review_regions.append({
                        "page": page_number,
                        "region_id": f"p{page_number}-formula-engine",
                        "detected_kind": "mathematical_formula",
                        "status": "needs_human_review",
                        "needs_human_review": True,
                        "error": f"Local formula OCR unavailable: {type(exc).__name__}",
                    })

            page_visual_regions = _visual_review_regions(page, page_number)
            if (
                visual_model_path is not None
                and page_index < max(0, int(settings.local_vision_max_pages or 0))
                and visual_candidates_used < max(0, int(settings.local_vision_max_regions or 0))
                and page_visual_regions
            ):
                if image is None:
                    image = _render_page(page)
                try:
                    candidate_regions = describe_visual_regions_sync(
                        image,
                        page_visual_regions,
                        visual_model_path,
                        max_candidates=min(
                            8,
                            int(settings.local_vision_max_regions or 8) - visual_candidates_used,
                        ),
                    )
                    candidates_by_id = {
                        item.get("region_id"): item
                        for item in candidate_regions
                        if item.get("region_id")
                    }
                    page_visual_regions = [
                        {**region, **candidates_by_id.get(region.get("region_id"), {})}
                        for region in page_visual_regions
                    ]
                    visual_candidates_used += len(candidate_regions)
                except Exception as exc:
                    for region in page_visual_regions:
                        region.setdefault("note", "Local vision analysis could not be completed; inspect the original page.")
                        region["vision_error"] = type(exc).__name__
            visual_regions.extend(page_visual_regions)
            for table in native_tables:
                table_rows = table.get("rows") or []
                table_text = "\n".join(
                    " | ".join(str(cell or "") for cell in row)
                    for row in table_rows
                ).strip()
                if not table_text:
                    continue
                x0, y0, x1, y1 = table["bbox"]
                blocks.append({
                    "block_id": table["table_id"],
                    "text": f"[Extracted table]\n{table_text}",
                    "layout_tag": "Table",
                    "reading_order": len(blocks),
                    "coordinates": {"x1": x0, "y1": y0, "x2": x1, "y2": y1},
                    "bbox_norm": [
                        max(0.0, min(1.0, x0 / max(page.rect.width, 1.0))),
                        max(0.0, min(1.0, y0 / max(page.rect.height, 1.0))),
                        max(0.0, min(1.0, x1 / max(page.rect.width, 1.0))),
                        max(0.0, min(1.0, y1 / max(page.rect.height, 1.0))),
                    ],
                    "confidence": 0.95,
                    "confidence_source": "pymupdf_native_table_extractor",
                    "needs_human_review": True,
                })
            ocr_verification = mark_blocks_unverified(
                blocks,
                "the lightweight Tesseract profile has no independent second OCR engine",
                provider="not available in lightweight Tesseract-only profile",
            )
            page_text = "\n".join(
                str(item.get("text") or "").strip()
                for item in blocks
                if str(item.get("text") or "").strip()
            )
            pages.append({
                "page_num": page_number,
                "image_width": int(page.rect.width),
                "image_height": int(page.rect.height),
                "blocks": blocks,
                "ocr_verification": ocr_verification,
                "extraction_method": extraction_method,
                "detected_script": next(
                    (item.get("detected_script") for item in blocks if item.get("detected_script")),
                    detect_script_language(page_text) if page_text else None,
                ),
                "formula_candidates": [
                    item for item in formula_candidates if item.get("page") == page_number
                ],
                "visual_regions": page_visual_regions,
                "tables": native_tables,
            })
            if page_text:
                text_pages.append(f"--- Page {page_number} ---\n{page_text}")
        extracted = _normalise_text("\n\n".join(text_pages))
        if not extracted:
            raise LocalOCRError(
                "No readable text was found by local OCR. Try a sharper scan, a higher contrast image or a tighter crop."
            )
        try:
            version = str(pytesseract.get_tesseract_version())
        except Exception:
            version = "unavailable"
        newspaper = build_newspaper_structure(pages)
        return {
            "text": extracted[:100000],
            "structure": {
                "newspaper": newspaper,
                "provider": "Tesseract OCR (local)",
                "provider_version": version[:80],
                "language_hint": source_language,
                "language_detection_mode": "local_script_osd" if source_language in {"", "auto", "unknown"} else "user_language_hint",
                "pages": pages,
                "ocr_verification": {
                    "provider": "not available in lightweight Tesseract-only profile",
                    "pages": [item["ocr_verification"] for item in pages],
                    "needs_review": sum(item["ocr_verification"]["needs_review"] for item in pages),
                    "policy": "Tesseract-only extraction is not automatically eligible for AI newspaper content without an independent OCR cross-check.",
                },
                "review_regions": review_regions[:MAX_REVIEW_REGIONS],
                "formula_candidates": formula_candidates[:MAX_REVIEW_REGIONS],
                "formula_ocr_enabled": bool(math_model_path),
                "formula_ocr_provider": "Pix2Text MFR-1.5 (local)" if math_model_path else None,
                "visual_regions": visual_regions[:MAX_REVIEW_REGIONS],
                "native_tables": [
                    table for item in pages for table in item.get("tables", [])
                ],
                "visual_model_enabled": bool(visual_model_path),
                "visual_model_status": (optional_model_status or {}).get("visual", "not_checked"),
                "math_model_status": (optional_model_status or {}).get("math", "not_checked"),
                "handwriting_model_status": (optional_model_status or {}).get("handwriting", "not_checked"),
                "visual_candidates_generated": visual_candidates_used,
                "visual_understanding": (
                    "local_vision_candidates_unverified"
                    if visual_candidates_used else
                    "visual_regions_detected_manual_review_required"
                    if visual_regions else
                    "no_large_embedded_images_detected"
                ),
                "handwriting_model_enabled": bool(
                    getattr(settings, "handwriting_ocr_enabled", False)
                    and (
                        _HANDWRITING_MODEL_PATH_OVERRIDE
                        or getattr(settings, "handwriting_ocr_model_path", "")
                    )
                ),
                "handwriting_model_error": _HANDWRITING_LOAD_ERROR,
                "remote_processing": False,
            },
        }
    finally:
        document.close()


class LocalOCRClient:
    """Synchronous local OCR adapter; call from the ARQ worker thread."""

    def extract_document(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        source_language: str,
    ) -> dict[str, Any]:
        return _extract_document_sync(content, filename, content_type, source_language)

    async def extract_document_async(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        source_language: str,
    ) -> dict[str, Any]:
        """Run the selected offline OCR engine without blocking the event loop.

        Tesseract mode is the low-memory profile. It preserves native PDF text/tables
        and detects visual regions, but does not claim handwriting, formula or diagram
        understanding that requires heavyweight model bundles.
        """
        if settings.document_ocr_engine == "tesseract":
            return await asyncio.to_thread(
                _extract_document_sync,
                content,
                filename,
                content_type,
                source_language,
            )
        return await extract_document_with_paddleocr_vl(
            content,
            filename,
            content_type,
            source_language,
        )



async def get_local_visual_observations(document: Any) -> list[dict[str, Any]]:
    """Expose low-confidence text, formula candidates and diagram review regions."""
    try:
        structure = json.loads(document.ocr_structured or "{}")
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(structure, dict):
        return []

    raw_regions: list[dict[str, Any]] = []
    for key in ("review_regions", "formula_candidates", "visual_regions"):
        values = structure.get(key)
        if isinstance(values, list):
            raw_regions.extend(item for item in values if isinstance(item, dict))

    observations: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any, Any]] = set()
    for item in raw_regions[: MAX_REVIEW_REGIONS * 3]:
        page = item.get("page")
        region_id = item.get("region_id")
        kind = item.get("detected_kind") or (
            "formula" if item.get("candidate_latex") else "low_confidence_text"
        )
        identity = (page, region_id, kind)
        if identity in seen:
            continue
        seen.add(identity)

        pix2text_candidate = item.get("pix2text_latex_candidate")
        qwen_latex_candidate = item.get("qwen_latex_candidate") or item.get("candidate_latex")
        latex_candidate = qwen_latex_candidate or pix2text_candidate
        handwriting_candidate = (
            item.get("candidate_transcription")
            or item.get("handwriting_transcription_candidate")
        )
        visual_candidate = item.get("candidate_description")
        visual_labels = item.get("candidate_visible_text")
        visual_relationships = item.get("candidate_relationships")
        visual_uncertainties = item.get("candidate_uncertainties")
        is_formula = bool(latex_candidate) or kind in {"mathematical_formula", "formula", "equation", "expression"}
        is_embedded_visual = (
            kind in {
                "embedded_image_or_diagram",
                "vector_graphic_or_diagram",
                "image",
                "figure",
                "diagram",
                "chart",
                "graph",
                "illustration",
                "flowchart",
                "plot",
                "schematic",
                "infographic",
                "picture",
                "graphic",
            }
            or any(
                token in str(kind).lower()
                for token in (
                    "image", "figure", "diagram", "chart", "graph", "illustration",
                    "flowchart", "plot", "schematic", "infographic", "picture", "graphic",
                )
            )
        )
        is_handwriting = (
            bool(handwriting_candidate)
            or item.get("task_kind") == "handwriting_ocr"
            or kind in {"handwriting", "handwritten", "low_confidence_text"}
        )
        if is_formula:
            status = "model_interpretation_unverified" if latex_candidate else "needs_human_review"
            uncertainty = (
                "The LaTeX candidate is unverified. Compare operators, superscripts, "
                "subscripts and symbols with the original image."
                if latex_candidate else
                "A mathematical region was flagged but no formula transcription was available."
            )
        elif is_embedded_visual:
            status = "model_interpretation_unverified" if visual_candidate else "needs_human_review"
            uncertainty = (
                "The local vision model's description and labels are candidates, not ground truth. "
                "Check every label, arrow, value and relationship against the original page."
                if visual_candidate else
                "The image/diagram was detected, but no local vision model is provisioned to interpret it."
            )
        elif is_handwriting:
            status = "model_interpretation_unverified" if handwriting_candidate else "needs_human_review"
            uncertainty = (
                "This local Qwen transcription candidate has not been verified against the original page."
                if handwriting_candidate else
                "The text region was routed to local handwriting/transcription review, but no usable candidate was returned."
            )
        else:
            status = "needs_human_review"
            uncertainty = "The region requires comparison with the original source page."

        observations.append({
            "page": page,
            "region_id": region_id,
            "detected_kind": kind,
            "detection_source": item.get("visual_model") or item.get("recognizer") or item.get("detection_source")
            or "PaddleOCR-VL local document parser",
            "ocr_text": item.get("ocr_text") or "",
            "ocr_confidence": item.get("ocr_confidence"),
            # Never label a Paddle/Qwen output as Pix2Text. Keep each recognizer's
            # output separate so the UI cannot report false independent agreement.
            "pix2text_latex_candidate": pix2text_candidate,
            "qwen_latex_candidate": qwen_latex_candidate,
            "candidate_latex": latex_candidate,
            "paddle_formula_text": item.get("paddle_formula_text"),
            "candidate_score": item.get("candidate_score"),
            "status": status,
            "needs_human_review": True,
            "observation": {
                "kind": "formula" if is_formula else (
                    "embedded_image_or_diagram" if is_embedded_visual else "handwriting" if is_handwriting else kind
                ),
                "transcription": latex_candidate or handwriting_candidate,
                "latex_candidate": latex_candidate,
                "structural_description": visual_candidate,
                "labels": visual_labels,
                "relationships": visual_relationships,
                "uncertainties": visual_uncertainties or [uncertainty],
                "needs_human_review": True,
            },
        })
        if len(observations) >= MAX_REVIEW_REGIONS:
            break
    return observations


