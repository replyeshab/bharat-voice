"""Offline multimodal document parser built on PaddleOCR-VL 1.8.

PaddleOCR-VL is the document-processing baseline. Qwen visual interpretation is an
optional specialist stage: if its model is unavailable, source regions remain queued
for review and the parser still returns verbatim OCR/layout evidence. No hosted
inference provider or online model download is used at runtime.
"""
from __future__ import annotations

import asyncio
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

import fitz
from PIL import Image

from app.core.config import settings
from app.services.image_documents import SUPPORTED_IMAGE_TYPES, image_document_to_pdf
from app.services.local_language_detection import detect_document_language
from app.services.local_math_verification import verify_formula_candidate
from app.services.local_visual_understanding import (
    describe_visual_regions_sync,
    prepare_local_vision_model_path,
)
from app.services.model_artifacts import ModelArtifactError, prepare_model_artifact

PRINTED_OCR_LANGUAGES = {
    "en", "as", "bn", "brx", "doi", "gu", "hi", "kn", "ks", "kok", "mai",
    "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}
MAX_PAGES = 30
RENDER_DPI = 240
MAX_VISUAL_REGIONS_PER_PAGE = 12

_FORMULA_TEXT_HINT = re.compile(
    r"(?:[=∑∫√≤≥≠≈∞±÷×∂∇∏∈∉∝∩∪∀∃⊂⊆⊕⊗↔→←⇒⇔²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉∴∵∠⟂∥∧∨ℝℤℕℚℂ]|"
    r"\\(?:d?frac|tfrac|sum|int|sqrt|lim|prod|begin|alpha|beta|theta|"
    r"matrix|pmatrix|bmatrix|vmatrix|Vmatrix|cases|aligned|det|vec|hat|bar|overline)|"
    r"[A-Za-z0-9]\s*[\^_]\s*(?:\{[^}]{1,32}\}|[A-Za-z0-9])|"
    r"\b(?:dy/dx|d[xy]\s*/\s*d[xy]|sin|cos|tan|log|ln)\s*\()",
    re.IGNORECASE,
)
_FORMULA_LABEL_TERMS = (
    "formula", "equation", "expression", "math", "matrix", "matrices",
    "display_formula", "inline_formula",
)
_VISUAL_LABEL_TERMS = (
    "image", "figure", "diagram", "chart", "graph", "illustration",
    "flowchart", "plot", "schematic", "infographic", "picture", "graphic",
    "circuit", "block_diagram", "network_diagram", "state_machine", "logic_gate",
    "algorithm_flowchart",
)


def _is_formula_region(label: str, text: str = "") -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", (label or "").lower())
    return any(term in normalized for term in _FORMULA_LABEL_TERMS) or bool(
        _FORMULA_TEXT_HINT.search(text or "")
    )


def _is_visual_region(label: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", (label or "").lower())
    return any(term in normalized for term in _VISUAL_LABEL_TERMS)

_PIPELINE: Any | None = None
_PIPELINE_ROOT: str | None = None
_PIPELINE_LOCK = threading.Lock()


class LocalDocumentParserError(RuntimeError):
    """Raised when the required offline document parser is not ready."""


def _bundle_root_is_valid(root: Path) -> bool:
    return (
        (root / "layout").is_dir()
        and any((root / "layout").iterdir())
        and (root / "vl_rec").is_dir()
        and any((root / "vl_rec").iterdir())
    )


async def prepare_document_parser_root() -> Path:
    """Resolve a complete local PaddleOCR-VL bundle; never download from model hubs."""
    configured = (settings.document_parser_model_path or "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
    else:
        try:
            root = await prepare_model_artifact("document_parser")
        except ModelArtifactError as exc:
            raise LocalDocumentParserError(
                "Required document_parser model bundle is missing. Upload the PaddleOCR-VL "
                "1.8 layout and recognition checkpoints to private B2 and configure "
                "LOCAL_MODEL_ARTIFACTS_JSON."
            ) from exc
    if not _bundle_root_is_valid(root):
        raise LocalDocumentParserError(
            "The document_parser bundle must contain populated layout/ and vl_rec/ directories."
        )
    return root


def _load_pipeline(root: Path):
    global _PIPELINE, _PIPELINE_ROOT
    resolved = str(root.resolve())
    with _PIPELINE_LOCK:
        if _PIPELINE is not None and _PIPELINE_ROOT == resolved:
            return _PIPELINE
        try:
            # The parser must be completely offline. Its model paths are explicit and local.
            from paddleocr import PaddleOCRVL

            pipeline = PaddleOCRVL(
                pipeline_version="v1.8",
                layout_detection_model_dir=str(root / "layout"),
                vl_rec_model_dir=str(root / "vl_rec"),
                use_layout_detection=True,
                use_chart_recognition=True,
                use_ocr_for_image_block=True,
                format_block_content=True,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                device=(settings.document_parser_device or "cpu"),
            )
        except Exception as exc:
            _PIPELINE = None
            _PIPELINE_ROOT = None
            raise LocalDocumentParserError(
                "PaddleOCR-VL could not load the required local layout and recognition models. "
                "Check the PaddleOCR/PaddlePaddle build, bundle contents and worker memory."
            ) from exc
        _PIPELINE = pipeline
        _PIPELINE_ROOT = resolved
        return _PIPELINE


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        return "\n".join(part for part in (_as_text(item) for item in value) if part)
    if isinstance(value, dict):
        for key in ("markdown_texts", "text", "content", "block_content"):
            if key in value:
                return _as_text(value[key])
    return ""


def _compose_page_text(markdown: str, blocks: list[dict[str, Any]]) -> str:
    """Keep Paddle Markdown and add OCR text from structured regions it omitted."""
    page_text = (markdown or "").strip()
    normalised_page = re.sub(r"\s+", " ", page_text).casefold()
    missing_regions: list[str] = []

    for block in blocks:
        block_text = str(block.get("text") or "").strip()
        normalised_block = re.sub(r"\s+", " ", block_text).casefold()
        if not normalised_block or normalised_block in normalised_page:
            continue
        label = str(block.get("layout_tag") or "region").strip()[:64]
        block_id = str(block.get("block_id") or "unknown")
        missing_regions.append(
            f"[Structured OCR region: {label}; {block_id}]\n{block_text}"
        )
        normalised_page = f"{normalised_page} {normalised_block}".strip()

    if missing_regions:
        supplement = (
            "[Structured OCR regions not present in the page Markdown]\n"
            + "\n\n".join(missing_regions)
        )
        return "\n\n".join(part for part in (page_text, supplement) if part)
    return page_text


def _result_payload(result: Any) -> dict[str, Any]:
    payload = getattr(result, "json", None)
    if callable(payload):
        payload = payload()
    if not isinstance(payload, dict):
        raise LocalDocumentParserError(
            "PaddleOCR-VL returned an unexpected result format; the page was not marked complete."
        )
    nested = payload.get("res")
    return nested if isinstance(nested, dict) else payload


def _normalise_block(
    raw: dict[str, Any],
    *,
    index: int,
    image_width: int,
    image_height: int,
    page_number: int,
) -> dict[str, Any] | None:
    bbox = raw.get("block_bbox")
    if bbox is None:
        return None
    try:
        values = bbox.tolist() if hasattr(bbox, "tolist") else bbox
        flattened: list[float] = []

        def collect_numbers(value: Any) -> None:
            if isinstance(value, (list, tuple)):
                for child in value:
                    collect_numbers(child)
            else:
                flattened.append(float(value))

        collect_numbers(values)
    except (TypeError, ValueError):
        return None

    # PaddleOCR-VL 1.8/PP-DocLayoutV4 may return four corners (8 values)
    # rather than the older axis-aligned [x0, y0, x1, y1] rectangle.
    if len(flattened) == 4:
        x0, y0, x1, y1 = flattened
    elif len(flattened) >= 8 and len(flattened) % 2 == 0:
        xs = flattened[0::2]
        ys = flattened[1::2]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    else:
        return None

    x0 = max(0.0, min(float(image_width), x0))
    x1 = max(x0, min(float(image_width), x1))
    y0 = max(0.0, min(float(image_height), y0))
    y1 = max(y0, min(float(image_height), y1))
    if x1 <= x0 or y1 <= y0:
        return None

    label = str(raw.get("block_label") or "text")
    content = _as_text(raw.get("block_content")).strip()
    try:
        order = int(raw.get("block_order", index))
    except (TypeError, ValueError):
        order = index
    region_id = f"p{page_number}-block-{raw.get('block_id', index)}"
    return {
        "block_id": region_id,
        "text": content,
        "layout_tag": label,
        "reading_order": order,
        "coordinates": {"x1": x0, "y1": y0, "x2": x1, "y2": y1},
        "bbox_norm": [
            x0 / max(image_width, 1),
            y0 / max(image_height, 1),
            x1 / max(image_width, 1),
            y1 / max(image_height, 1),
        ],
        "confidence": raw.get("confidence"),
        "confidence_source": "PaddleOCR-VL-1.8",
        "needs_human_review": True,
        "page": page_number,
        "detected_kind": label.lower(),
    }

def _render_page(page: fitz.Page) -> Image.Image:
    pixmap = page.get_pixmap(
        matrix=fitz.Matrix(RENDER_DPI / 72, RENDER_DPI / 72),
        colorspace=fitz.csRGB,
        alpha=False,
    )
    import io

    return Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")


def _selected_visual_page_indices(total_pages: int, max_pages: int) -> set[int]:
    """Spread a small visual-inference budget across the document, not just its start."""
    if total_pages <= 0 or max_pages <= 0:
        return set()
    if total_pages <= max_pages:
        return set(range(total_pages))
    if max_pages == 1:
        return {total_pages // 2}
    return {
        round(index * (total_pages - 1) / (max_pages - 1))
        for index in range(max_pages)
    }


def _extract_sync(
    content: bytes,
    filename: str,
    content_type: str,
    source_language: str,
    parser_root: Path,
    vision_model_path: Path | None,
) -> dict[str, Any]:
    if not content:
        raise LocalDocumentParserError("The uploaded document is empty.")
    if content_type == "application/pdf":
        pdf_bytes = content
    elif content_type in SUPPORTED_IMAGE_TYPES:
        try:
            pdf_bytes = image_document_to_pdf(content, content_type)
        except ValueError as exc:
            raise LocalDocumentParserError(str(exc)) from exc
    else:
        raise LocalDocumentParserError("The local multimodal parser accepts PDF and raster images.")

    try:
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise LocalDocumentParserError("The uploaded file could not be opened as a document.") from exc

    try:
        if document.page_count < 1:
            raise LocalDocumentParserError("The document contains no pages.")
        if document.page_count > MAX_PAGES:
            raise LocalDocumentParserError(f"Document parsing is limited to {MAX_PAGES} pages.")
        pipeline = _load_pipeline(parser_root)
        pages: list[dict[str, Any]] = []
        text_pages: list[str] = []
        all_visual_regions: list[dict[str, Any]] = []
        formula_candidates: list[dict[str, Any]] = []
        low_confidence_regions: list[dict[str, Any]] = []
        visual_page_indices = _selected_visual_page_indices(
            document.page_count,
            max(0, int(settings.local_vision_max_pages)),
        )

        for page_index in range(document.page_count):
            page_number = page_index + 1
            page = document.load_page(page_index)
            image = _render_page(page)
            image_width, image_height = image.size
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
                image_path = Path(handle.name)
            try:
                image.save(image_path, format="PNG")
                predictions = list(
                    pipeline.predict(
                        str(image_path),
                        use_layout_deform=True,
                        use_ocr_for_image_block=True,
                        format_block_content=True,
                    )
                )
            except Exception as exc:
                raise LocalDocumentParserError(
                    f"PaddleOCR-VL failed on page {page_number}; the document was not marked complete."
                ) from exc
            finally:
                image_path.unlink(missing_ok=True)

            if not predictions:
                raise LocalDocumentParserError(
                    f"PaddleOCR-VL returned no page result for page {page_number}."
                )
            result = predictions[0]
            payload = _result_payload(result)
            raw_blocks = payload.get("parsing_res_list")
            if not isinstance(raw_blocks, list):
                raise LocalDocumentParserError(
                    f"PaddleOCR-VL omitted structured layout blocks on page {page_number}."
                )
            blocks = [
                block for index, raw in enumerate(raw_blocks)
                if isinstance(raw, dict)
                for block in [_normalise_block(
                    raw,
                    index=index,
                    image_width=image_width,
                    image_height=image_height,
                    page_number=page_number,
                )]
                if block is not None
            ]
            blocks.sort(key=lambda item: item["reading_order"])

            markdown = _as_text(getattr(result, "markdown", None))
            if not markdown:
                markdown = "\n".join(
                    item["text"] for item in blocks if item.get("text")
                )

            visual_regions: list[dict[str, Any]] = []
            formula_regions: list[dict[str, Any]] = []
            for block in blocks:
                label = str(block.get("layout_tag") or "").lower()
                region_base = {
                    **block,
                    "region_id": block["block_id"],
                    "page": page_number,
                    "status": "needs_visual_review",
                    "needs_human_review": True,
                }
                if _is_visual_region(label):
                    visual_regions.append({
                        **region_base,
                        "detected_kind": label or "figure",
                    })
                if _is_formula_region(label, str(block.get("text") or "")):
                    formula_regions.append({
                        **region_base,
                        "detected_kind": "mathematical_formula",
                        "task_kind": "math_formula_ocr",
                        # Paddle's recognizer output is preserved as source OCR.
                        # Qwen will produce a separate LaTeX candidate below.
                        "ocr_text": block.get("text") or "",
                        "paddle_formula_text": block.get("text") or "",
                        "candidate_latex": None,
                    })
                try:
                    confidence = float(block.get("confidence"))
                except (TypeError, ValueError):
                    confidence = None
                label_is_handwriting = any(
                    term in label for term in ("handwriting", "handwritten", "hand_written")
                )
                if label_is_handwriting or (
                    isinstance(confidence, (int, float)) and confidence < 0.65
                ):
                    low_confidence_regions.append({
                        **block,
                        "page": page_number,
                        "region_id": block["block_id"],
                        "detected_kind": "handwriting" if label_is_handwriting else "low_confidence_text",
                        "task_kind": "handwriting_ocr",
                        "status": "needs_visual_review",
                        "needs_human_review": True,
                    })

            # Qwen receives distinct tasks: formula-to-LaTeX transcription,
            # diagram/chart description, and original-script handwriting candidates.
            # A page-level handwriting audit is also required because Paddle layout
            # labels/confidence can miss neat or high-confidence handwriting.
            # It returns a separate candidate only when Qwen explicitly detects
            # handwriting; it never replaces the primary Paddle OCR transcript.
            handwriting_page_region = {
                "block_id": f"p{page_number}-handwriting-page-audit",
                "region_id": f"p{page_number}-handwriting-page-audit",
                "page": page_number,
                "layout_tag": "page_handwriting_audit",
                "detected_kind": "handwriting_page_audit",
                "task_kind": "handwriting_ocr",
                "bbox_norm": [0.0, 0.0, 1.0, 1.0],
                "status": "needs_visual_review",
                "needs_human_review": True,
            }
            # Formula regions are prioritised, then diagrams/charts, then handwriting
            # candidates. A strict per-page budget prevents unbounded GPU work.
            raw_vision_tasks = [
                *formula_regions,
                *visual_regions,
                *low_confidence_regions,
            ]
            seen_region_ids: set[str] = set()
            vision_tasks = []
            for task in raw_vision_tasks:
                region_id = str(task.get("region_id") or "")
                if not region_id or region_id in seen_region_ids:
                    continue
                seen_region_ids.add(region_id)
                vision_tasks.append(task)
            vision_tasks = vision_tasks[:max(0, min(int(settings.local_vision_max_regions), 12))]
            # Full-page handwriting audits are expensive. Run them only when layout/OCR
            # has already surfaced uncertain or handwriting-like content on this page.
            if low_confidence_regions:
                vision_tasks.append(handwriting_page_region)
            visual_candidates: list[dict[str, Any]] = []
            if (
                vision_model_path is not None
                and page_index in visual_page_indices
                and vision_tasks
            ):
                visual_candidates.extend(
                    describe_visual_regions_sync(
                        image,
                        vision_tasks,
                        vision_model_path,
                        max_candidates=len(vision_tasks),
                    )
                )
            candidate_map = {
                item.get("region_id"): item
                for item in visual_candidates
                if item.get("region_id")
            }
            handwriting_page_candidate = candidate_map.get(
                handwriting_page_region["region_id"]
            )
            if (
                handwriting_page_candidate
                and handwriting_page_candidate.get("handwriting_detected") is True
                and handwriting_page_candidate.get("candidate_transcription")
            ):
                all_visual_regions.append({
                    **handwriting_page_region,
                    **handwriting_page_candidate,
                    "detected_kind": "handwriting_page_audit",
                    "status": "model_interpretation_unverified",
                    "needs_human_review": True,
                })
            visual_regions = [
                {
                    **region,
                    **candidate_map.get(region.get("region_id"), {}),
                    "status": (
                        "model_interpretation_unverified"
                        if candidate_map.get(region.get("region_id"), {}).get("candidate_description")
                        else "needs_human_review"
                    ),
                }
                for region in visual_regions
            ]
            low_confidence_regions = [
                {
                    **region,
                    **candidate_map.get(region.get("region_id"), {}),
                    "status": (
                        "model_interpretation_unverified"
                        if candidate_map.get(region.get("region_id"), {}).get("candidate_transcription")
                        else "needs_human_review"
                    ),
                }
                for region in low_confidence_regions
            ]
            formula_regions = [
                {
                    **region,
                    **candidate_map.get(region.get("region_id"), {}),
                    "candidate_latex": (
                        candidate_map.get(region.get("region_id"), {}).get("candidate_latex")
                    ),
                    "qwen_latex_candidate": (
                        candidate_map.get(region.get("region_id"), {}).get("candidate_latex")
                    ),
                    "candidate_verification": verify_formula_candidate(
                        str(region.get("paddle_formula_text") or region.get("ocr_text") or ""),
                        candidate_map.get(region.get("region_id"), {}).get("candidate_latex"),
                    ),
                    "status": (
                        "model_interpretation_unverified"
                        if candidate_map.get(region.get("region_id"), {}).get("candidate_latex")
                        else "needs_human_review"
                    ),
                }
                for region in formula_regions
            ]
            formula_candidates.extend(formula_regions)
            # A failed specialist inference must not discard source OCR/layout evidence.
            # Regions without a usable candidate remain explicitly marked for human review.

            all_visual_regions.extend(visual_regions)
            all_visual_regions.extend(formula_regions)
            all_visual_regions.extend(low_confidence_regions)
            # Do not merge visual-model prose into verbatim OCR text. The candidate
            # descriptions stay in structure.visual_regions and are retrieved only
            # through the separately labelled UNVERIFIED visual-evidence channel.
            page_text = _compose_page_text(markdown, blocks)
            has_visual_description = any(
                str(item.get("candidate_description") or "").strip()
                for item in visual_regions
            )
            has_detected_content = bool(blocks or visual_regions or formula_regions)
            if not page_text and not has_visual_description and not has_detected_content:
                raise LocalDocumentParserError(
                    f"No readable text, formula, table or visual region was detected on page {page_number}."
                )
            if not page_text:
                page_text = (
                    "[Visual-content page. Detected regions are preserved separately; "
                    "no verified visual interpretation is available. Consult the original page image.]"
                )

            pages.append({
                "page_num": page_number,
                "image_width": image_width,
                "image_height": image_height,
                "blocks": blocks,
                "markdown": markdown,
                "extraction_method": "paddleocr_vl_1_8_local",
                "detected_script": detect_document_language(markdown).get("script_family"),
                "formula_candidates": [
                    item for item in formula_candidates if item.get("page") == page_number
                ],
                "visual_regions": visual_regions,
                "tables": [
                    item for item in blocks
                    if "table" in str(item.get("layout_tag") or "").lower()
                ],
            })
            text_pages.append(f"--- Page {page_number} ---\n{page_text}")

        extracted = "\n\n".join(text_pages).strip()
        if not extracted:
            raise LocalDocumentParserError(
                "The local parser produced no usable document content."
            )

        return {
            "text": extracted[:100000],
            "structure": {
                "provider": "PaddleOCR-VL 1.8 (local, offline)",
                "provider_version": "1.8",
                "language_hint": source_language,
                "language_detection_mode": "local_script_detection_with_ambiguity_review",
                "pages": pages,
                "review_regions": low_confidence_regions[:240],
                "formula_candidates": formula_candidates[:240],
                "formula_ocr_enabled": True,
                "formula_ocr_provider": (
                    "PaddleOCR-VL 1.8 + Qwen2.5-VL (unverified candidates)"
                    if vision_model_path is not None else "PaddleOCR-VL 1.8 (source OCR only)"
                ),
                "visual_regions": all_visual_regions[:240],
                "native_tables": [table for page in pages for table in page["tables"]],
                "visual_model_enabled": vision_model_path is not None,
                "visual_model_status": (
                    "enabled_unverified_candidates" if vision_model_path is not None
                    else "not_provisioned_regions_preserved_for_review"
                ),
                "math_model_status": (
                    "paddleocr_vl_plus_unverified_qwen_candidates"
                    if vision_model_path is not None else "paddleocr_vl_source_text_review_required"
                ),
                "handwriting_model_status": (
                    "paddle_primary_plus_unverified_qwen_candidates"
                    if vision_model_path is not None else "paddle_primary_review_regions_only"
                ),
                "visual_candidates_generated": sum(
                    bool(item.get("candidate_description")) for item in all_visual_regions
                ),
                "visual_understanding": (
                    "local_visual_candidates_unverified" if vision_model_path is not None
                    else "visual_regions_preserved_for_human_review"
                ),
                "handwriting_model_enabled": True,
                "handwriting_candidate_enrichment_enabled": vision_model_path is not None,
                "handwriting_model_error": None,
                "remote_processing": False,
                "model_selection": "automatic_multimodal_page_and_region_routing",
            },
        }
    finally:
        document.close()


async def extract_document_with_paddleocr_vl(
    content: bytes,
    filename: str,
    content_type: str,
    source_language: str,
) -> dict[str, Any]:
    """Run local parsing and enrich with Qwen only when that capability is provisioned."""
    parser_root = await prepare_document_parser_root()
    try:
        vision_model_path = await prepare_local_vision_model_path()
    except Exception:
        # Never fabricate a description when the VLM is absent. Keep detected regions
        # and let the UI present them for review while searchable OCR remains usable.
        vision_model_path = None
    return await asyncio.to_thread(
        _extract_sync,
        content,
        filename,
        content_type,
        source_language,
        parser_root,
        vision_model_path,
    )