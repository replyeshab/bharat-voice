"""Offline IndicTrans2 translation for supported scheduled Indic languages.

The service loads only model files already present on the backend. It never downloads
weights at runtime and never falls back to a hosted translation provider.
"""
from __future__ import annotations

import asyncio
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

from app.core.config import settings

LANGUAGE_TAGS = {
    "en": "eng_Latn",
    "as": "asm_Beng",
    "bn": "ben_Beng",
    "brx": "brx_Deva",
    "doi": "doi_Deva",
    "gu": "guj_Gujr",
    "hi": "hin_Deva",
    "kn": "kan_Knda",
    "ks": "kas_Arab",
    "kok": "gom_Deva",
    "mai": "mai_Deva",
    "ml": "mal_Mlym",
    "mni": "mni_Mtei",
    "mr": "mar_Deva",
    "ne": "npi_Deva",
    "or": "ory_Orya",
    "pa": "pan_Guru",
    "sa": "san_Deva",
    "sat": "sat_Olck",
    "sd": "snd_Arab",
    "ta": "tam_Taml",
    "te": "tel_Telu",
    "ur": "urd_Arab",
}

_MODEL_LOCK = threading.Lock()
_MODELS: dict[str, tuple[Any, Any, Any, Any]] = {}


class LocalTranslationError(RuntimeError):
    """Raised when a compatible offline translation model is unavailable."""


def _normalise_language(value: str) -> str:
    return (value or "").strip().lower().replace("_", "-").split("-", 1)[0]


def _numeric_fingerprint(text: str) -> list[str]:
    """Normalize digit scripts and compare numbers without locale separators."""
    normalized = "".join(
        str(unicodedata.digit(char)) if char.isdigit() else char
        for char in (text or "")
    )
    values = re.findall(r"(?<!\w)\d+(?:[.,:/-]\d+)*(?:\s?%)?", normalized)
    return sorted(
        "".join(char for char in value if char.isdigit())
        + ("%" if "%" in value else "")
        for value in values
    )


def _model_family(source: str, target: str) -> str:
    if source == "en":
        return "en-indic"
    if target == "en":
        return "indic-en"
    return "indic-indic"


def _load_model(family: str, model_root: str | None = None) -> tuple[Any, Any, Any, Any]:
    root = Path(model_root or settings.indictrans2_model_root or "").expanduser()
    model_path = root / family
    if not (model_root or settings.indictrans2_model_root) or not model_path.is_dir():
        raise LocalTranslationError(
            f"The local IndicTrans2 '{family}' model is not installed. "
            "Provision its model files in Backblaze B2 and mount/cache them on the worker."
        )

    cache_key = str(model_path.resolve())
    with _MODEL_LOCK:
        if cache_key in _MODELS:
            return _MODELS[cache_key]
        try:
            import torch
            from IndicTransToolkit import IndicProcessor
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(
                str(model_path), trust_remote_code=True, local_files_only=True
            )
            model = AutoModelForSeq2SeqLM.from_pretrained(
                str(model_path), trust_remote_code=True, local_files_only=True
            )
            model.eval()
            processor = IndicProcessor(inference=True)
        except Exception as exc:
            raise LocalTranslationError(
                "The local IndicTrans2 model could not be loaded. Check its files, "
                "optional dependencies, and worker memory."
            ) from exc
        loaded = (tokenizer, model, processor, torch)
        _MODELS[cache_key] = loaded
        return loaded


def translate_text_sync(text: str, source_language: str, target_language: str, model_root: str | None = None) -> str:
    source = _normalise_language(source_language)
    target = _normalise_language(target_language)
    if source not in LANGUAGE_TAGS or target not in LANGUAGE_TAGS:
        raise LocalTranslationError(
            "This offline model supports the 22 scheduled Indic languages and English. "
            "Gondi, Mundari, Khasi, Garo and Kokborok need separately validated models."
        )
    if source == target:
        return text
    if not (text or "").strip():
        raise LocalTranslationError("There is no text to translate.")

    family = _model_family(source, target)
    tokenizer, model, processor, torch = _load_model(family, model_root)
    source_tag = LANGUAGE_TAGS[source]
    target_tag = LANGUAGE_TAGS[target]

    # Preserve paragraph boundaries and bound model memory for long documents.
    paragraphs = [part for part in text.splitlines()]
    translated_paragraphs: list[str] = []
    batch_limit = 4
    # Keep chunks comfortably below the model's 512-token ceiling. Newspaper
    # paragraphs often contain names, dates and numerals that must not be cut
    # off by tokenizer truncation.
    max_input_chars = 800
    chunks: list[tuple[int, str]] = []
    for index, paragraph in enumerate(paragraphs):
        remaining = paragraph.strip()
        if not remaining:
            chunks.append((index, ""))
            continue
        while remaining:
            boundary = min(len(remaining), max_input_chars)
            if boundary < len(remaining):
                split_at = remaining.rfind(" ", 0, boundary)
                if split_at > boundary // 2:
                    boundary = split_at
            chunks.append((index, remaining[:boundary].strip()))
            remaining = remaining[boundary:].strip()

    translated_by_paragraph: dict[int, list[str]] = {}
    for offset in range(0, len(chunks), batch_limit):
        batch = chunks[offset : offset + batch_limit]
        source_texts = [item[1] for item in batch if item[1]]
        if not source_texts:
            continue
        try:
            prepared = processor.preprocess_batch(
                source_texts, src_lang=source_tag, tgt_lang=target_tag
            )
            encoded = tokenizer(
                prepared,
                truncation=False,
                padding="longest",
                return_tensors="pt",
            )
            input_ids = encoded.get("input_ids")
            if input_ids is None or int(input_ids.shape[-1]) > 512:
                raise ValueError("A translation segment exceeds the model context window; split it into shorter sentences.")
            with torch.inference_mode():
                generated = model.generate(
                    **encoded,
                    use_cache=True,
                    min_length=0,
                    max_length=512,
                    num_beams=4,
                    num_return_sequences=1,
                )
            decoded = tokenizer.batch_decode(generated, skip_special_tokens=True)
            translated = processor.postprocess_batch(decoded, lang=target_tag)
            if len(translated) != len(source_texts):
                raise ValueError("Translation model returned an incomplete batch.")
            if any(not isinstance(item, str) or not item.strip() for item in translated):
                raise ValueError("Translation model returned an empty segment.")
        except Exception as exc:
            safe_details = {
                "Translation model returned an incomplete batch.",
                "Translation model returned an empty segment.",
                "A translation segment exceeds the model context window; split it into shorter sentences.",
            }
            detail = str(exc) if isinstance(exc, ValueError) and str(exc) in safe_details else (
                "Offline translation failed for this language pair. The source text was not changed."
            )
            raise LocalTranslationError(detail) from exc

        result_index = 0
        for paragraph_index, chunk in batch:
            if not chunk:
                translated_by_paragraph.setdefault(paragraph_index, []).append("")
                continue
            translated_by_paragraph.setdefault(paragraph_index, []).append(
                translated[result_index]
            )
            result_index += 1

    for index in range(len(paragraphs)):
        pieces = translated_by_paragraph.get(index, [])
        translated_paragraphs.append(" ".join(piece for piece in pieces if piece))
    result = "\n".join(translated_paragraphs).strip()
    if _numeric_fingerprint(text) != _numeric_fingerprint(result):
        raise LocalTranslationError(
            "Translation changed or omitted numeric facts. The original newspaper text was preserved; verify dates, amounts and figures against the source."
        )
    return result


async def translate_text(text: str, source_language: str, target_language: str) -> str:
    source = _normalise_language(source_language)
    target = _normalise_language(target_language)
    if source not in LANGUAGE_TAGS or target not in LANGUAGE_TAGS:
        raise LocalTranslationError(
            "This offline model supports English and the 22 scheduled Indic languages."
        )
    if source == target:
        return text
    family = _model_family(source, target)
    model_root = settings.indictrans2_model_root
    if not model_root or not (Path(model_root).expanduser() / family).is_dir():
        try:
            from app.services.model_artifacts import prepare_model_artifact

            model_root = str(await prepare_model_artifact("indictrans2"))
        except Exception as exc:
            from app.services.model_artifacts import ModelArtifactError
            from app.services.storage import StorageError

            detail = (
                str(exc)
                if isinstance(exc, (ModelArtifactError, StorageError))
                else type(exc).__name__
            )
            raise LocalTranslationError(
                "Offline IndicTrans2 is not ready. Check the required 'indictrans2' "
                "entry in LOCAL_MODEL_ARTIFACTS_JSON, its private B2 object, bucket "
                "permissions and SHA-256. Staging detail: " + detail
            ) from exc
    if not (Path(model_root).expanduser() / family).is_dir():
        raise LocalTranslationError(
            f"The private IndicTrans2 archive does not contain the required '{family}' model."
        )
    return await asyncio.to_thread(
        translate_text_sync, text, source, target, model_root
    )



async def prepare_translation_bundle() -> Path:
    """Stage and validate all three IndicTrans2 directions before the worker is ready."""
    model_root = settings.indictrans2_model_root
    if model_root:
        root = Path(model_root).expanduser().resolve()
    else:
        try:
            from app.services.model_artifacts import prepare_model_artifact
            root = await prepare_model_artifact("indictrans2")
        except Exception as exc:
            from app.services.model_artifacts import ModelArtifactError
            from app.services.storage import StorageError

            detail = (
                str(exc)
                if isinstance(exc, (ModelArtifactError, StorageError))
                else type(exc).__name__
            )
            raise LocalTranslationError(
                "The required offline IndicTrans2 bundle is not ready. Check the "
                "'indictrans2' entry in LOCAL_MODEL_ARTIFACTS_JSON and the private "
                "B2 object. Staging detail: " + detail
            ) from exc
    required = ("en-indic", "indic-en", "indic-indic")
    if any(not (root / family).is_dir() or not any((root / family).iterdir()) for family in required):
        raise LocalTranslationError(
            "IndicTrans2 must include populated en-indic/, indic-en/ and indic-indic/ model directories."
        )
    return root
