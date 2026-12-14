"""Optional local Qwen2.5-VL image/diagram understanding.

The model is loaded only from a mounted path or a SHA-256-verified private B2 archive.
Every output is a candidate description, never a replacement for OCR or source evidence.
"""
from __future__ import annotations

import asyncio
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
    """Raised when the optional local vision model is unavailable."""


async def prepare_local_vision_model_path() -> Path | None:
    if not settings.local_vision_enabled:
        return None
    configured = (settings.local_vision_model_path or "").strip()
    if configured:
        path = Path(configured).expanduser().resolve()
        if not path.is_dir() or not any(path.iterdir()):
            raise LocalVisionError("LOCAL_VISION_MODEL_PATH is not a populated model directory.")
        return path

    from app.services.model_artifacts import (
        ModelArtifactError,
        is_model_artifact_configured,
        prepare_model_artifact,
    )

    if not is_model_artifact_configured("local_vision"):
        return None
    try:
        root = await prepare_model_artifact("local_vision")
    except ModelArtifactError as exc:
        raise LocalVisionError("The configured local vision model could not be staged from private B2.") from exc
    if not any(root.iterdir()):
        raise LocalVisionError("The private local_vision archive is empty.")
    return root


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


def _load_model(model_path: Path):
    global _MODEL, _PROCESSOR, _MODEL_PATH
    resolved = str(model_path.resolve())
    with _MODEL_LOCK:
        if _MODEL is not None and _MODEL_PATH == resolved:
            return _MODEL, _PROCESSOR
        try:
            import torch
            from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

            if torch.cuda.is_available():
                _, total_vram = torch.cuda.mem_get_info()
                if total_vram / (1024 ** 3) < float(settings.local_vision_min_vram_gb):
                    raise LocalVisionError(
                        f"Local vision needs at least {settings.local_vision_min_vram_gb:.1f} GB GPU memory."
                    )
                target_device = "cuda"
            else:
                memory_limit = _memory_limit_gb()
                if memory_limit is not None and memory_limit < float(settings.local_vision_min_ram_gb):
                    raise LocalVisionError(
                        f"Local vision needs at least {settings.local_vision_min_ram_gb:.1f} GB container RAM."
                    )
                target_device = "cpu"

            processor = AutoProcessor.from_pretrained(
                resolved,
                local_files_only=True,
                trust_remote_code=False,
                min_pixels=256 * 28 * 28,
                max_pixels=1024 * 28 * 28,
            )
            dtype = torch.bfloat16 if torch.cuda.is_available() else "auto"
            model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
                resolved,
                local_files_only=True,
                trust_remote_code=False,
                torch_dtype=dtype,
                low_cpu_mem_usage=True,
                attn_implementation="sdpa",
            )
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


def _describe_sync(
    image: Image.Image,
    regions: list[dict[str, Any]],
    model_path: Path,
    max_candidates: int,
) -> list[dict[str, Any]]:
    import torch
    from qwen_vl_utils import process_vision_info

    model, processor = _load_model(model_path)
    results: list[dict[str, Any]] = []
    candidates = [
        item for item in regions
        if item.get("status") == "needs_visual_review"
        and item.get("bbox_norm")
    ][: max(0, min(max_candidates, 12))]

    for item in candidates:
        crop = _crop_region(image, item["bbox_norm"])
        if crop is None:
            continue
        instructions = (
            "Inspect this crop from a study document. Return a JSON object with keys "
            "description, visible_labels, visible_text, relationships, and uncertainties. "
            "Describe only what is visually present. Transcribe labels exactly when legible. "
            "Do not guess the subject, values, causal meaning, or missing steps. "
            "For a chart, distinguish axis labels, legend labels, units and plotted trends. "
            "For a diagram, distinguish visible boxes, arrows and labels from inferred meaning. "
            "For a photograph, describe only observable content. Mark unreadable content as uncertain."
        )
        messages = [{
            "role": "user",
            "content": [
                {"type": "image", "image": crop},
                {"type": "text", "text": instructions},
            ],
        }]
        try:
            prompt = processor.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            image_inputs, video_inputs = process_vision_info(messages)
            encoded = processor(
                text=[prompt],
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
                    max_new_tokens=320,
                    do_sample=False,
                )
            trimmed = [
                output_ids[len(input_ids):]
                for input_ids, output_ids in zip(encoded.input_ids, generated)
            ]
            raw = processor.batch_decode(
                trimmed,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=False,
            )[0].strip()
        except Exception:
            raw = ""

        parsed: dict[str, Any] = {}
        try:
            candidate = raw[raw.find("{"): raw.rfind("}") + 1]
            parsed = json.loads(candidate) if candidate else {}
        except (json.JSONDecodeError, TypeError, ValueError):
            parsed = {}

        description = str(parsed.get("description") or raw).strip()[:1800]
        visible_text = parsed.get("visible_text") or parsed.get("visible_labels") or []
        relationships = parsed.get("relationships") or []
        uncertainties = parsed.get("uncertainties") or []
        results.append({
            **item,
            "candidate_description": description or None,
            "candidate_visible_text": visible_text,
            "candidate_relationships": relationships,
            "candidate_uncertainties": uncertainties,
            "visual_model": "Qwen2.5-VL (local)",
            "status": "model_interpretation_unverified" if description else "needs_visual_review",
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
