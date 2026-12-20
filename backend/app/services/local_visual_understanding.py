"""Required local Qwen2.5-VL image/diagram understanding.

The model is loaded only from a mounted path or a SHA-256-verified private B2 archive.
Every output is a candidate description, never a replacement for OCR or source evidence.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from app.core.config import settings

_MODEL: Any | None = None
_CHAT_HANDLER: Any | None = None
_MODEL_PATH: str | None = None
_MODEL_LOCK = threading.Lock()


class LocalVisionError(RuntimeError):
    """Raised when the required local vision model is unavailable."""


async def prepare_local_vision_model_path() -> Path:
    """Resolve the mandatory CPU-only Qwen2.5-VL GGUF bundle."""
    if not settings.local_vision_enabled:
        raise LocalVisionError(
            "LOCAL_VISION_ENABLED must remain true; image/diagram understanding is a core capability."
        )
    configured = (settings.local_vision_model_path or "").strip()
    try:
        if configured:
            path = Path(configured).expanduser().resolve()
        else:
            from app.services.model_artifacts import prepare_model_artifact

            path = await prepare_model_artifact("local_vision")
        from app.services.model_artifacts import validate_core_model_bundle

        if not path.is_dir():
            raise LocalVisionError("LOCAL_VISION_MODEL_PATH must be a directory containing the model bundle.")
        validate_core_model_bundle("local_vision", path)
        _vision_model_files(path)
        return path
    except LocalVisionError:
        raise
    except Exception as exc:
        raise LocalVisionError(
            "The required local Qwen vision model is unavailable. Provision the local_vision private B2 "
            "archive with one Qwen2.5-VL GGUF model and one matching mmproj GGUF file."
        ) from exc


def _vision_model_files(root: Path) -> tuple[Path, Path]:
    """Find exactly one quantized vision model and one multimodal projector."""
    files = [item for item in root.rglob("*.gguf") if item.is_file()]
    projectors = [item for item in files if "mmproj" in item.name.casefold()]
    models = [item for item in files if "mmproj" not in item.name.casefold()]
    if len(models) != 1 or len(projectors) != 1:
        raise LocalVisionError(
            "The local_vision bundle must contain exactly one model .gguf and exactly one mmproj .gguf file."
        )
    return models[0], projectors[0]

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
    """Enforce the CPU-only memory floor; this path never probes or uses a GPU."""
    memory_limit = _memory_limit_gb()
    required = float(settings.local_vision_min_ram_gb)
    if memory_limit is not None and memory_limit < required:
        raise LocalVisionError(
            f"CPU-only local vision requires at least {required:.1f} GB container RAM "
            "for the quantized Qwen2.5-VL model and document parser."
        )


def _cpu_qwen_chat_handler_type():
    """Build a Qwen handler whose multimodal projector is explicitly CPU-only.

    llama-cpp-python's Qwen25VLChatHandler enables GPU use for the multimodal
    context by default. This override is required even when Llama uses n_gpu_layers=0.
    """
    import llama_cpp
    from llama_cpp.llama_chat_format import Qwen25VLChatHandler, suppress_stdout_stderr

    class CPUOnlyQwen25VLChatHandler(Qwen25VLChatHandler):
        def _init_mtmd_context(self, llama_model):
            if self.mtmd_ctx is not None:
                return

            with suppress_stdout_stderr(disable=self.verbose):
                ctx_params = self._mtmd_cpp.mtmd_context_params_default()
                ctx_params.use_gpu = False
                ctx_params.print_timings = self.verbose
                ctx_params.n_threads = llama_model.n_threads
                ctx_params.flash_attn_type = (
                    llama_cpp.LLAMA_FLASH_ATTN_TYPE_ENABLED
                    if (
                        llama_model.context_params.flash_attn_type
                        == llama_cpp.LLAMA_FLASH_ATTN_TYPE_ENABLED
                    )
                    else llama_cpp.LLAMA_FLASH_ATTN_TYPE_DISABLED
                )
                self.mtmd_ctx = self._mtmd_cpp.mtmd_init_from_file(
                    self.clip_model_path.encode(), llama_model.model, ctx_params
                )
                if self.mtmd_ctx is None:
                    raise LocalVisionError(
                        f"Failed to load the CPU multimodal projector: {self.clip_model_path}"
                    )
                if not self._mtmd_cpp.mtmd_support_vision(self.mtmd_ctx):
                    raise LocalVisionError("The configured local vision model does not support image input.")

                def mtmd_free():
                    with suppress_stdout_stderr(disable=self.verbose):
                        if self.mtmd_ctx is not None:
                            self._mtmd_cpp.mtmd_free(self.mtmd_ctx)
                            self.mtmd_ctx = None

                llama_model._stack.callback(mtmd_free)

    return CPUOnlyQwen25VLChatHandler


def _load_model(model_path: Path):
    global _MODEL, _CHAT_HANDLER, _MODEL_PATH
    resolved = str(model_path.resolve())
    with _MODEL_LOCK:
        if _MODEL is not None and _MODEL_PATH == resolved:
            return _MODEL, _CHAT_HANDLER
        try:
            from llama_cpp import Llama

            validate_local_vision_resources()
            model_file, mmproj_file = _vision_model_files(model_path)
            handler_type = _cpu_qwen_chat_handler_type()
            chat_handler = handler_type(
                clip_model_path=str(mmproj_file),
                verbose=False,
            )
            model = Llama(
                model_path=str(model_file),
                chat_handler=chat_handler,
                n_ctx=4096,
                n_batch=128,
                n_threads=max(1, min(int(getattr(settings, "local_llm_threads", 4)), 8)),
                n_gpu_layers=0,
                use_mmap=True,
                verbose=False,
            )
        except LocalVisionError:
            _MODEL = None
            _CHAT_HANDLER = None
            _MODEL_PATH = None
            raise
        except Exception as exc:
            _MODEL = None
            _CHAT_HANDLER = None
            _MODEL_PATH = None
            raise LocalVisionError(
                "The CPU-only Qwen2.5-VL GGUF model could not be loaded. Check the model/projector "
                "files, llama-cpp-python CPU wheel and available worker RAM."
            ) from exc
        _MODEL = model
        _CHAT_HANDLER = chat_handler
        _MODEL_PATH = resolved
        return _MODEL, _CHAT_HANDLER


def _image_data_uri(image: Image.Image) -> str:
    """Encode a bounded RGB crop as a data URI for llama.cpp's multimodal handler."""
    prepared = image.convert("RGB")
    if max(prepared.size) > 1280:
        prepared.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    prepared.save(buffer, format="PNG", optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"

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
        if not result["description"]:
            result["uncertainties"].append(
                "The structured visual response did not contain a usable description."
            )

    return result


def _describe_sync(
    image: Image.Image,
    regions: list[dict[str, Any]],
    model_path: Path,
    max_candidates: int,
) -> list[dict[str, Any]]:
    model, _chat_handler = _load_model(model_path)
    results: list[dict[str, Any]] = []
    candidates = [
        item for item in regions
        if item.get("status") == "needs_visual_review"
        and item.get("bbox_norm")
    ][: max(0, min(max_candidates, 12))]

    for item in candidates:
        crop = _crop_region(image, item["bbox_norm"])
        if crop is None:
            results.append({
                **item,
                "candidate_description": None,
                "candidate_transcription": None,
                "candidate_latex": None,
                "visual_model": "Qwen2.5-VL-3B Q4_K_M (CPU)",
                "skip_reason": "region_crop_too_small_or_invalid",
                "status": "needs_visual_review",
                "needs_human_review": True,
            })
            continue
        task_kind = item.get("task_kind")
        if task_kind == "handwriting_ocr":
            instructions = (
                "Inspect this crop from a multilingual study document. First decide whether "
                "any content is handwritten, printed, or mixed. Return a JSON object with keys "
                "handwriting_detected, transcription, script, language_guess, confidence, "
                "and uncertainties. If handwriting_detected is false, set transcription to null. "
                "If the crop is mixed, transcribe only the handwritten spans and do not copy "
                "printed text into the candidate. Preserve the original writing system, line "
                "breaks, punctuation, numbers, symbols and diacritics. Do not translate, normalize "
                "spelling, complete missing words, or invent unclear characters. Preserve each "
                "derivation line separately. Do not conflate 0/O, 1/l/I, x/×, minus/dash, or "
                "similar technical symbols; mark genuinely ambiguous characters as [unclear]. "
                "Use [unclear] only for unreadable spans. Mark language_guess as null when uncertain."
            )
        elif task_kind == "math_formula_ocr":
            instructions = (
                "Transcribe the mathematical expression in this crop into syntactically valid "
                "LaTeX. Do not solve, simplify, explain, or infer missing steps. Preserve every "
                "visible operator, sign, number, variable, superscript, subscript, fraction, "
                "root, bracket, matrix, Greek symbol, integral, summation, limit, and equation "
                "alignment. Preserve line breaks for multi-line derivations. For matrices, preserve "
                "row boundaries, column order, delimiters and every cell; never flatten or reorder "
                "entries. Preserve equation alignment and all visible conditions. Return only a JSON "
                "object with keys latex, confidence, and uncertainties. If a symbol is unclear, "
                "write \\text{[unclear]} at that position and describe the uncertainty; never "
                "guess it. Treat the original image as the source of truth."
            )
        else:
            instructions = (
                "Inspect this crop from a study document. Return a JSON object with keys "
                "description, visible_labels, visible_text, relationships, and uncertainties. "
                "Describe only what is visually present. Transcribe labels exactly when legible. "
                "Do not guess the subject, values, causal meaning, or missing steps. "
                "For a chart, distinguish axis labels, legend labels, units and plotted trends; "
                "copy numeric values only when legible and never estimate missing values. For an "
                "engineering diagram, distinguish components, wires/arrows, junctions, labels and "
                "arrow direction. For a flowchart/state machine, preserve node labels and edge "
                "direction. Report relationships only when an actual connector or arrow is visible; "
                "mark unclear arrowheads, crossings and unreadable labels as uncertain. Do not infer "
                "causality or circuit connectivity from proximity alone. For a photograph, describe "
                "only observable content. Mark unreadable content as uncertain."
            )
        messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": _image_data_uri(crop)}},
                {"type": "text", "text": instructions},
            ],
        }]
        generation_failed = False
        try:
            completion = model.create_chat_completion(
                messages=messages,
                max_tokens=768 if task_kind in {"math_formula_ocr", "handwriting_ocr"} else 320,
                temperature=0.0,
                top_p=0.9,
                repeat_penalty=1.05,
            )
            choices = completion.get("choices") if isinstance(completion, dict) else None
            message = choices[0].get("message") if isinstance(choices, list) and choices else None
            raw = message.get("content", "") if isinstance(message, dict) else ""
            if not isinstance(raw, str):
                raw = ""
        except Exception:
            raw = ""
            generation_failed = True

        normalized = _normalise_model_response(raw, str(task_kind or "visual_description"))
        is_formula_task = task_kind == "math_formula_ocr"
        is_handwriting_task = task_kind == "handwriting_ocr"
        description = normalized["description"] or ""
        transcription = normalized["transcription"] or ""
        candidate_latex = normalized["latex"]
        handwriting_detected = normalized["handwriting_detected"]
        visible_text = normalized["visible_text"]
        relationships = normalized["relationships"]
        uncertainties = normalized["uncertainties"]
        candidate_ok = (
            bool(candidate_latex) if is_formula_task else
            bool(transcription) if is_handwriting_task and handwriting_detected else
            bool(description)
        )
        results.append({
            **item,
            "candidate_description": description or None,
            "candidate_transcription": transcription or None,
            "candidate_latex": candidate_latex or None,
            "handwriting_detected": handwriting_detected if is_handwriting_task else False,
            "candidate_language_guess": normalized["language_guess"],
            "candidate_confidence": normalized["confidence"],
            "candidate_visible_text": visible_text,
            "candidate_relationships": relationships,
            "candidate_uncertainties": uncertainties,
            "candidate_response_valid": normalized["response_valid"],
            "visual_model": "Qwen2.5-VL-3B Q4_K_M (CPU)",
            "vision_error": "inference_failed" if generation_failed else None,
            "status": "model_interpretation_unverified" if candidate_ok else "needs_visual_review",
            "needs_human_review": True,
        })
    return results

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
