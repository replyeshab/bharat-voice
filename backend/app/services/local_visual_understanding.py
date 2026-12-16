"""Required local Qwen2.5-VL image/diagram understanding.

The model is loaded only from a mounted path or a SHA-256-verified private B2 archive.
Every output is a candidate description, never a replacement for OCR or source evidence.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from app.core.config import settings

_MODEL: Any | None = None
_PROCESSOR: Any | None = None
_MODEL_PATH: str | None = None
_MODEL_LOCK = threading.Lock()


class LocalVisionError(RuntimeError):
    """Raised when the required local vision model is unavailable."""


async def prepare_local_vision_model_path() -> Path:
    """Resolve the mandatory local Qwen model from a mounted path or private B2."""
    if not settings.local_vision_enabled:
        raise LocalVisionError("LOCAL_VISION_ENABLED must remain true; image/diagram understanding is a core capability.")
    configured = (settings.local_vision_model_path or "").strip()
    if configured:
        path = Path(configured).expanduser().resolve()
    else:
        try:
            from app.services.model_artifacts import (
                ModelArtifactError,
                prepare_model_artifact,
                validate_core_model_bundle,
            )

            root = await prepare_model_artifact("local_vision")
            validate_core_model_bundle("local_vision", root)
            path = root
        except Exception as exc:
            raise LocalVisionError(
                "The required local Qwen vision model is unavailable. Provision the local_vision "
                "private B2 archive before starting the OCR worker."
            ) from exc
    if not path.is_dir() or not (path / "config.json").is_file():
        raise LocalVisionError("LOCAL_VISION_MODEL_PATH must contain a complete local model snapshot.")
    has_weights = any(path.glob("*.safetensors")) or any(path.glob("*.safetensors.index.json")) or any(
        path.glob("pytorch_model*.bin")
    )
    if not has_weights:
        raise LocalVisionError("The local vision model snapshot does not contain model weights.")
    return path


def _memory_limit_gb() -> float | None:
    """Read the container memory limit where available, then fall back to host RAM."""
    for candidate in (
        Path("/sys/fs/cgroup/memory.max"),
        Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
    ):
        try:
            raw = candidate.read_text(encoding="ascii").strip()
            if raw and raw != "max":
                value = int(raw)
                if value > 0:
                    return value / (1024 ** 3)
        except (OSError, ValueError):
            continue
    try:
        return (
            int(os.sysconf("SC_PAGE_SIZE")) * int(os.sysconf("SC_PHYS_PAGES"))
            / (1024 ** 3)
        )
    except (OSError, ValueError, AttributeError):
        return None



def validate_local_vision_resources() -> None:
    """Fail worker startup when the mandatory local vision model cannot fit."""
    try:
        import torch
    except Exception as exc:
        raise LocalVisionError("PyTorch is required for local Qwen image/diagram understanding.") from exc
    if torch.cuda.is_available():
        try:
            free_vram, _total_vram = torch.cuda.mem_get_info()
        except Exception as exc:
            raise LocalVisionError("GPU memory could not be inspected for the local vision model.") from exc
        quantized_available = (
            bool(settings.local_vision_4bit_enabled)
            and importlib.util.find_spec("bitsandbytes") is not None
        )
        minimum_vram = (
            float(settings.local_vision_min_quantized_vram_gb)
            if quantized_available else float(settings.local_vision_min_vram_gb)
        )
        if free_vram / (1024 ** 3) < minimum_vram:
            raise LocalVisionError(
                f"Local vision requires at least {minimum_vram:.1f} GB free GPU memory "
                f"({'4-bit' if quantized_available else 'full precision'} mode)."
            )
        return
    memory_limit = _memory_limit_gb()
    if memory_limit is not None and memory_limit < float(settings.local_vision_min_ram_gb):
        raise LocalVisionError(
            f"Local vision requires at least {settings.local_vision_min_ram_gb:.1f} GB container RAM."
        )


def _load_model(model_path: Path):
    global _MODEL, _PROCESSOR, _MODEL_PATH
    resolved = str(model_path.resolve())
    with _MODEL_LOCK:
        if _MODEL is not None and _MODEL_PATH == resolved:
            return _MODEL, _PROCESSOR
        try:
            import torch
            from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

            validate_local_vision_resources()
            target_device = "cuda" if torch.cuda.is_available() else "cpu"

            processor = AutoProcessor.from_pretrained(
                resolved,
                local_files_only=True,
                trust_remote_code=False,
                min_pixels=128 * 28 * 28,
                max_pixels=512 * 28 * 28,
            )
            use_4bit = (
                torch.cuda.is_available()
                and bool(settings.local_vision_4bit_enabled)
                and importlib.util.find_spec("bitsandbytes") is not None
            )
            load_options: dict[str, Any] = {
                "local_files_only": True,
                "trust_remote_code": False,
                "low_cpu_mem_usage": True,
                "attn_implementation": "sdpa",
            }
            if use_4bit:
                from transformers import BitsAndBytesConfig

                load_options["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=torch.float16,
                    bnb_4bit_use_double_quant=True,
                )
                load_options["device_map"] = "auto"
            else:
                load_options["torch_dtype"] = (
                    torch.bfloat16 if torch.cuda.is_available() else "auto"
                )
            model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
                resolved,
                **load_options,
            )
            if not use_4bit:
                model.to(target_device)
            model.eval()
        except LocalVisionError:
            _MODEL = None
            _PROCESSOR = None
            _MODEL_PATH = None
            raise
        except Exception as exc:
            _MODEL = None
            _PROCESSOR = None
            _MODEL_PATH = None
            raise LocalVisionError(
                "The local Qwen2.5-VL model could not be loaded. Check model files, optional dependencies and worker memory."
            ) from exc
        _MODEL = model
        _PROCESSOR = processor
        _MODEL_PATH = resolved
        return _MODEL, _PROCESSOR


def _crop_region(image: Image.Image, bbox_norm: list[float] | tuple[float, ...]) -> Image.Image | None:
    if len(bbox_norm) != 4:
        return None
    try:
        left, top, right, bottom = [float(item) for item in bbox_norm]
    except (TypeError, ValueError):
        return None
    x0 = max(0, min(image.width - 1, int(left * image.width)))
    y0 = max(0, min(image.height - 1, int(top * image.height)))
    x1 = max(x0 + 1, min(image.width, int(right * image.width)))
    y1 = max(y0 + 1, min(image.height, int(bottom * image.height)))
    if x1 - x0 < 12 or y1 - y0 < 12:
        return None
    return image.crop((x0, y0, x1, y1)).convert("RGB")


def _is_explicit_true(value: Any) -> bool:
    """Accept only an explicit positive boolean-like value from model JSON."""
    return value is True or (
        isinstance(value, str) and value.strip().casefold() in {"true", "yes", "1"}
    )


def _bounded_text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.replace("\x00", "").strip()
    return cleaned[:limit] or None


def _bounded_string_list(value: Any, *, max_items: int = 24, max_chars: int = 240) -> list[str]:
    if isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, list):
        raw_items = value
    else:
        return []
    output: list[str] = []
    for item in raw_items:
        cleaned = _bounded_text(item, max_chars)
        if cleaned and cleaned not in output:
            output.append(cleaned)
        if len(output) >= max_items:
            break
    return output


def _bounded_graph_items(value: Any, *, kind: str) -> list[dict[str, str]]:
    """Validate model-proposed graph nodes/edges without treating them as ground truth."""
    if not isinstance(value, list):
        return []
    output: list[dict[str, str]] = []
    limit = 32 if kind == "nodes" else 48
    for item in value[:limit]:
        if not isinstance(item, dict):
            continue
        if kind == "nodes":
            node_id = _bounded_text(item.get("id"), 48)
            label = _bounded_text(item.get("label"), 160)
            node_kind = _bounded_text(item.get("kind"), 48)
            if not node_id or not label:
                continue
            record = {"id": node_id, "label": label}
            if node_kind:
                record["kind"] = node_kind
        else:
            source = _bounded_text(item.get("from"), 48)
            target = _bounded_text(item.get("to"), 48)
            evidence = _bounded_text(item.get("visual_evidence"), 240)
            if not source or not target or not evidence:
                continue
            record = {"from": source, "to": target, "visual_evidence": evidence}
            for field in ("label", "direction"):
                value_text = _bounded_text(item.get(field), 80)
                if value_text:
                    record[field] = value_text
        if record not in output:
            output.append(record)
    return output


def _bounded_confidence(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    if not 0.0 <= numeric <= 1.0:
        return None
    return numeric


def _latex_braces_balanced(value: str) -> bool:
    """Check unescaped curly-group balance without pretending to parse all LaTeX."""
    depth = 0
    for index, char in enumerate(value):
        if char not in "{}":
            continue
        backslashes = 0
        cursor = index - 1
        while cursor >= 0 and value[cursor] == "\\":
            backslashes += 1
            cursor -= 1
        if backslashes % 2:
            continue
        if char == "{":
            depth += 1
        else:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _clean_latex_candidate(value: Any) -> tuple[str | None, str | None]:
    candidate = _bounded_text(value, 4000)
    if not candidate:
        return None, "The vision response did not contain a usable LaTeX string."
    fence = chr(96) * 3
    for language in ("latex", "tex", ""):
        candidate = candidate.removeprefix(fence + language).strip()
    candidate = candidate.removesuffix(fence).strip()
    if candidate.startswith(r"\(") and candidate.endswith(r"\)"):
        candidate = candidate[2:-2].strip()
    elif candidate.startswith(r"\[") and candidate.endswith(r"\]"):
        candidate = candidate[2:-2].strip()
    elif candidate.startswith("$$") and candidate.endswith("$$"):
        candidate = candidate[2:-2].strip()
    elif candidate.startswith("$") and candidate.endswith("$"):
        candidate = candidate[1:-1].strip()
    if not candidate:
        return None, "The vision response contained an empty LaTeX expression."
    if not _latex_braces_balanced(candidate):
        return None, "The LaTeX candidate has unbalanced curly braces and was withheld."
    return candidate, None


def _normalise_model_response(raw: str, task_kind: str) -> dict[str, Any]:
    """Accept only bounded, task-shaped JSON; never promote free-form model prose."""
    parsed: dict[str, Any] = {}
    try:
        start, end = raw.find("{"), raw.rfind("}")
        candidate = raw[start:end + 1] if start >= 0 and end > start else ""
        decoded = json.loads(candidate) if candidate else None
        if isinstance(decoded, dict):
            parsed = decoded
    except (json.JSONDecodeError, TypeError, ValueError):
        parsed = {}

    result: dict[str, Any] = {
        "response_valid": bool(parsed),
        "description": None,
        "transcription": None,
        "latex": None,
        "handwriting_detected": False,
        "script": None,
        "language_guess": None,
        "confidence": None,
        "visible_text": [],
        "relationships": [],
        "diagram_nodes": [],
        "diagram_edges": [],
        "chart_axes": [],
        "chart_series": [],
        "chart_data_points": [],
        "uncertainties": _bounded_string_list(parsed.get("uncertainties")),
    }
    if not parsed:
        result["uncertainties"] = [
            "The visual model did not return a valid JSON object; no transcription or description was accepted."
        ]
        return result

    result["confidence"] = _bounded_confidence(parsed.get("confidence"))
    if task_kind == "math_formula_ocr":
        latex_value = (
            parsed.get("latex")
            if isinstance(parsed.get("latex"), str)
            else parsed.get("latex_candidate")
            if isinstance(parsed.get("latex_candidate"), str)
            else parsed.get("transcription")
        )
        latex, issue = _clean_latex_candidate(latex_value)
        result["latex"] = latex
        if issue:
            result["uncertainties"].append(issue)
    elif task_kind == "handwriting_ocr":
        detected = _is_explicit_true(parsed.get("handwriting_detected"))
        result["handwriting_detected"] = detected
        result["script"] = _bounded_text(parsed.get("script"), 48)
        result["language_guess"] = _bounded_text(parsed.get("language_guess"), 48)
        if detected:
            transcription = _bounded_text(parsed.get("transcription"), 1800)
            result["transcription"] = transcription
            if not transcription:
                result["uncertainties"].append(
                    "Handwriting was flagged, but no structured transcription was returned."
                )
        else:
            result["uncertainties"].append(
                "No explicit handwriting detection was returned; no handwriting transcription was accepted."
            )
    else:
        result["description"] = _bounded_text(parsed.get("description"), 1800)
        result["visible_text"] = _bounded_string_list(
            parsed.get("visible_text") or parsed.get("visible_labels")
        )
        result["relationships"] = _bounded_string_list(
            parsed.get("relationships"), max_items=32, max_chars=320
        )
        nodes = _bounded_graph_items(parsed.get("nodes"), kind="nodes")
        node_ids = {item["id"] for item in nodes}
        edges = _bounded_graph_items(parsed.get("edges"), kind="edges")
        result["diagram_nodes"] = nodes
        result["diagram_edges"] = [
            edge for edge in edges
            if edge["from"] in node_ids and edge["to"] in node_ids
        ]
        if edges and len(result["diagram_edges"]) != len(edges):
            result["uncertainties"].append(
                "Some proposed diagram edges referenced missing or invalid nodes and were discarded."
            )
        axes = parsed.get("axes")
        if isinstance(axes, list):
            for axis in axes[:4]:
                if not isinstance(axis, dict):
                    continue
                axis_name = _bounded_text(axis.get("axis"), 8)
                axis_label = _bounded_text(axis.get("label"), 120)
                axis_unit = _bounded_text(axis.get("unit"), 48)
                if axis_name in {"x", "y", "z"} and axis_label:
                    result["chart_axes"].append({
                        "axis": axis_name,
                        "label": axis_label,
                        "unit": axis_unit,
                    })
        series = parsed.get("series")
        if isinstance(series, list):
            for item in series[:12]:
                if not isinstance(item, dict):
                    continue
                label = _bounded_text(item.get("label"), 120)
                if not label:
                    continue
                result["chart_series"].append({
                    "id": _bounded_text(item.get("id"), 32) or f"series-{len(result['chart_series']) + 1}",
                    "label": label,
                    "legend_text": _bounded_text(item.get("legend_text"), 120),
                })
        points = parsed.get("data_points")
        if isinstance(points, list):
            valid_series = {item["id"] for item in result["chart_series"]}
            for point in points[:160]:
                if not isinstance(point, dict):
                    continue
                x_value = _bounded_text(str(point.get("x")), 48) if point.get("x") is not None else None
                y_value = _bounded_text(str(point.get("y")), 48) if point.get("y") is not None else None
                if not x_value or not y_value:
                    continue
                record = {"x": x_value, "y": y_value}
                series_id = _bounded_text(point.get("series_id"), 32)
                if series_id and series_id in valid_series:
                    record["series_id"] = series_id
                result["chart_data_points"].append(record)
        if not result["description"]:
            result["uncertainties"].append(
                "The structured visual response did not contain a usable description."
            )

    return result


def _task_instructions(task_kind: str | None) -> str:
    if task_kind == "handwriting_ocr":
        return (
            "Inspect this crop from a multilingual study document. First decide whether "
            "any content is handwritten, printed, or mixed. Return a JSON object with keys "
            "handwriting_detected, transcription, script, language_guess, confidence, "
            "and uncertainties. If handwriting_detected is false, set transcription to null. "
            "If the crop is mixed, transcribe only handwritten spans. Preserve the original "
            "writing system, line breaks, punctuation, numbers, symbols and diacritics. Do not "
            "translate, normalize spelling, complete missing words, or invent unclear characters. "
            "Preserve derivation lines separately. Do not conflate 0/O, 1/l/I, x/× or minus/dash; "
            "mark genuinely ambiguous characters as [unclear]."
        )
    if task_kind == "math_formula_ocr":
        return (
            "Transcribe the mathematical expression in this crop into syntactically valid "
            "LaTeX. Do not solve, simplify, explain, or infer missing steps. Preserve every "
            "visible operator, sign, number, variable, superscript, subscript, fraction, root, "
            "bracket, matrix, Greek symbol, integral, summation, limit and equation alignment. "
            "Preserve matrix rows and columns. Return JSON with latex, confidence and uncertainties. "
            "Use \\text{[unclear]} for unreadable symbols; never guess."
        )
    return (
        "Inspect this crop from a study document. Return JSON with description, visible_labels, "
        "visible_text, relationships, nodes, edges, axes, series, data_points and uncertainties. "
        "Describe only visible content. Nodes use {id,label,kind}; edges use "
        "{from,to,label,direction,visual_evidence}, with endpoints referencing node ids and "
        "evidence describing a visible connector or arrowhead. Do not infer connections from "
        "proximity. For charts use axes {axis,label,unit}, series {id,label,legend_text}, and "
        "data_points {series_id,x,y}. Copy values only when legible; never estimate or interpolate. "
        "For engineering diagrams distinguish components, wires, junctions and arrow direction. "
        "All observations remain unverified candidates tied to this source crop."
    )


def _normalise_candidate_result(item: dict[str, Any], raw: str, failed: bool) -> dict[str, Any]:
    task_kind = str(item.get("task_kind") or "visual_description")
    normalized = _normalise_model_response(raw, task_kind)
    is_formula_task = task_kind == "math_formula_ocr"
    is_handwriting_task = task_kind == "handwriting_ocr"
    description = normalized["description"] or ""
    transcription = normalized["transcription"] or ""
    candidate_latex = normalized["latex"]
    handwriting_detected = normalized["handwriting_detected"]
    chart_axes = normalized["chart_axes"]
    chart_series = normalized["chart_series"]
    chart_data_points = normalized["chart_data_points"]
    diagram_nodes = normalized["diagram_nodes"]
    diagram_edges = normalized["diagram_edges"]
    candidate_ok = (
        bool(candidate_latex) if is_formula_task else
        bool(transcription) if is_handwriting_task and handwriting_detected else
        bool(
            description or chart_axes or chart_series or chart_data_points
            or diagram_nodes or diagram_edges
        )
    )
    return {
        **item,
        "candidate_description": description or None,
        "candidate_transcription": transcription or None,
        "candidate_latex": candidate_latex or None,
        "handwriting_detected": handwriting_detected if is_handwriting_task else False,
        "candidate_language_guess": normalized["language_guess"],
        "candidate_confidence": normalized["confidence"],
        "candidate_visible_text": normalized["visible_text"],
        "candidate_relationships": normalized["relationships"],
        "candidate_diagram_nodes": diagram_nodes,
        "candidate_diagram_edges": diagram_edges,
        "candidate_chart_axes": chart_axes,
        "candidate_chart_series": chart_series,
        "candidate_chart_data_points": chart_data_points,
        "candidate_uncertainties": normalized["uncertainties"],
        "candidate_response_valid": normalized["response_valid"],
        "visual_model": "Qwen2.5-VL (local)",
        "vision_error": "inference_failed" if failed else None,
        "status": "model_interpretation_unverified" if candidate_ok else "needs_visual_review",
        "needs_human_review": True,
    }


def _run_vision_microbatch(
    model: Any,
    processor: Any,
    conversations: list[list[dict[str, Any]]],
    max_new_tokens: int,
) -> list[tuple[str, bool]]:
    """Run one micro-batch, recursively splitting it if memory is insufficient."""
    import torch
    from qwen_vl_utils import process_vision_info

    try:
        prompts = [
            processor.apply_chat_template(
                conversation,
                tokenize=False,
                add_generation_prompt=True,
            )
            for conversation in conversations
        ]
        image_inputs, video_inputs = process_vision_info(conversations)
        encoded = processor(
            text=prompts,
            images=image_inputs,
            videos=video_inputs,
            padding=True,
            return_tensors="pt",
        )
        device = next(model.parameters()).device
        encoded = encoded.to(device)
        with torch.inference_mode():
            generated = model.generate(
                **encoded,
                max_new_tokens=max_new_tokens,
                do_sample=False,
            )
        trimmed = [
            output_ids[len(input_ids):]
            for input_ids, output_ids in zip(encoded.input_ids, generated)
        ]
        decoded = processor.batch_decode(
            trimmed,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )
        if len(decoded) != len(conversations):
            raise RuntimeError("vision model returned an unexpected batch size")
        return [(str(item).strip(), False) for item in decoded]
    except Exception:
        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
        if len(conversations) > 1:
            midpoint = len(conversations) // 2
            return (
                _run_vision_microbatch(model, processor, conversations[:midpoint], max_new_tokens)
                + _run_vision_microbatch(model, processor, conversations[midpoint:], max_new_tokens)
            )
        return [("", True)]


def _describe_sync(
    image: Image.Image,
    regions: list[dict[str, Any]],
    model_path: Path,
    max_candidates: int,
) -> list[dict[str, Any]]:
    """Run bounded same-task micro-batches; preserve source region ordering."""
    import torch
    from qwen_vl_utils import process_vision_info

    model, processor = _load_model(model_path)
    candidates = [
        item for item in regions
        if item.get("status") == "needs_visual_review" and item.get("bbox_norm")
    ][: max(0, min(max_candidates, 12))]
    results_by_index: dict[int, dict[str, Any]] = {}
    grouped: dict[str, list[tuple[int, dict[str, Any], Image.Image]]] = {}

    for index, item in enumerate(candidates):
        crop = _crop_region(image, item["bbox_norm"])
        if crop is None:
            results_by_index[index] = {
                **item,
                "candidate_description": None,
                "candidate_transcription": None,
                "candidate_latex": None,
                "visual_model": "Qwen2.5-VL (local)",
                "skip_reason": "region_crop_too_small_or_invalid",
                "status": "needs_visual_review",
                "needs_human_review": True,
            }
            continue
        task_kind = str(item.get("task_kind") or "visual_description")
        grouped.setdefault(task_kind, []).append((index, item, crop))

    batch_size = max(1, min(int(settings.local_vision_batch_size), 4))
    for task_kind, task_items in grouped.items():
        max_new_tokens = (
            384 if task_kind == "math_formula_ocr"
            else 512 if task_kind == "handwriting_ocr"
            else 160
        )
        for offset in range(0, len(task_items), batch_size):
            batch = task_items[offset:offset + batch_size]
            conversations = [
                [{
                    "role": "user",
                    "content": [
                        {"type": "image", "image": crop},
                        {"type": "text", "text": _task_instructions(task_kind)},
                    ],
                }]
                for _, _, crop in batch
            ]
            batch_results = _run_vision_microbatch(
                model,
                processor,
                conversations,
                max_new_tokens,
            )
            for (original_index, item, _crop), (raw, failed) in zip(batch, batch_results):
                results_by_index[original_index] = _normalise_candidate_result(
                    item, raw, failed
                )

    return [results_by_index[index] for index in sorted(results_by_index)]


def describe_visual_regions_sync(
    image: Image.Image,
    regions: list[dict[str, Any]],
    model_path: Path | None,
    *,
    max_candidates: int = 8,
) -> list[dict[str, Any]]:
    """Synchronous adapter for use inside the worker's document processing thread."""
    if model_path is None or not regions:
        return []
    return _describe_sync(image, regions, model_path, max_candidates)


async def describe_visual_regions(
    image: Image.Image,
    regions: list[dict[str, Any]],
    model_path: Path | None,
    *,
    max_candidates: int = 8,
) -> list[dict[str, Any]]:
    if model_path is None or not regions:
        return []
    return await asyncio.to_thread(
        _describe_sync,
        image,
        regions,
        model_path,
        max_candidates,
    )
