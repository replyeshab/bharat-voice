"""SraVaani ASR adapter backed by ARTPARK-IISc's public Hugging Face Space.

The model weights are open-source MIT, but this adapter does not download or
run the ~900 MB checkpoint on the Render instance. Audio is uploaded to the
official hosted Gradio Space for inference, so service availability and
third-party processing are controlled by ARTPARK/Hugging Face.
"""
import asyncio
import mimetypes
import re
import tempfile
from pathlib import Path
from typing import Any

from app.core.config import settings


DEFAULT_SPACE_ID = "ARTPARK-IISc/SraVaani-Multilingual-ASR"
SUPPORTED_LANGUAGE_CODES = {
    # Scheduled / common languages in the SraVaani checkpoint.
    "as", "bn", "brx", "doi", "en", "gu", "hi", "kn", "kok", "mai",
    "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te",
    # Regional and low-resource languages exposed in BharatVoice.
    "gon", "grt", "trp",
}
LANGUAGE_NAMES = {
    "assamese": "as", "bengali": "bn", "bodo": "brx", "dogri": "doi",
    "english": "en", "garo": "grt", "gondi": "gon", "gujarati": "gu",
    "hindi": "hi", "kannada": "kn", "kokborok": "trp", "konkani": "kok",
    "maithili": "mai", "malayalam": "ml", "manipuri": "mni",
    "meiteilon": "mni", "marathi": "mr", "nepali": "ne", "odia": "or",
    "oriya": "or", "punjabi": "pa", "sanskrit": "sa", "santali": "sat",
    "sindhi": "sd", "tamil": "ta", "telugu": "te",
}


class SraVaaniProviderError(RuntimeError):
    """Raised when the official SraVaani hosted demo is unavailable or rejects audio."""


def _short_language_code(value: str | None) -> str:
    raw = (value or "").strip().lower().replace("_", "-")
    if not raw:
        return "unknown"
    short = raw.split("-", 1)[0]
    if short in SUPPORTED_LANGUAGE_CODES:
        return short
    normalized_name = re.sub(r"[^a-z]+", "", raw)
    return LANGUAGE_NAMES.get(normalized_name, "unknown")


def _audio_suffix(filename: str, content_type: str) -> str:
    suffix = Path(filename or "").suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        return suffix
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    known_suffixes = {
        "audio/webm": ".webm",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/wave": ".wav",
        "audio/mpeg": ".mp3",
        "audio/mp3": ".mp3",
        "audio/mp4": ".m4a",
        "audio/x-m4a": ".m4a",
        "audio/ogg": ".ogg",
    }
    guessed = known_suffixes.get(mime) or (mimetypes.guess_extension(mime) if mime else None)
    return guessed or ".webm"


def _extract_transcript(result: Any) -> tuple[str, str]:
    """Extract transcript and an optional language label from common Gradio outputs."""
    language = "unknown"

    def visit(value: Any) -> list[str]:
        nonlocal language
        if isinstance(value, str):
            text = value.strip()
            match = re.search(
                r"(?:detected\s+)?language(?:\s+code)?\s*[:=\-]\s*([A-Za-z][A-Za-z -]{1,30})",
                text,
                flags=re.IGNORECASE,
            )
            if match:
                language = _short_language_code(match.group(1))
                text = re.sub(
                    r"^.*?(?:detected\s+)?language(?:\s+code)?\s*[:=\-]\s*[^\n]+\n?",
                    "",
                    text,
                    count=1,
                    flags=re.IGNORECASE,
                ).strip()
            text = re.sub(r"^(?:transcript|transcription|recognized text)\s*[:=]\s*", "", text, flags=re.IGNORECASE)
            return [text] if text else []
        if isinstance(value, dict):
            for key in ("language_code", "detected_language", "language", "lang"):
                if key in value and isinstance(value[key], str):
                    language = _short_language_code(value[key])
                    break
            preferred = ("transcript", "transcription", "text", "prediction", "output", "result")
            values: list[str] = []
            for key in preferred:
                if key in value:
                    values.extend(visit(value[key]))
            if values:
                return values
            for key, item in value.items():
                if key not in {"language", "language_code", "detected_language", "lang"}:
                    values.extend(visit(item))
            return values
        if isinstance(value, (list, tuple)):
            values: list[str] = []
            for item in value:
                values.extend(visit(item))
            return values
        return []

    chunks = visit(result)
    transcript = "\n".join(part for part in chunks if part).strip()
    return transcript, language


class SraVaaniClient:
    def __init__(self, space_id: str | None = None) -> None:
        self.space_id = (space_id or settings.sravaani_space_id or DEFAULT_SPACE_ID).strip()
        self.token = settings.huggingface_token
        if not self.space_id:
            raise SraVaaniProviderError("SRAVAANI_SPACE_ID is empty.")

    @staticmethod
    def _predict_remote(space_id: str, audio_path: str) -> Any:
        try:
            from gradio_client import Client, handle_file
        except ImportError as exc:
            raise SraVaaniProviderError(
                "The SraVaani Gradio client is not installed. Redeploy the backend dependencies."
            ) from exc

        try:
            client = Client(space_id, token=settings.huggingface_token, verbose=False)
            api = client.view_api(print_info=False, return_format="dict")
            if not isinstance(api, dict):
                raise SraVaaniProviderError(
                    "The public SraVaani demo did not expose its Gradio API description."
                )
        except Exception as exc:
            raise SraVaaniProviderError(
                "Could not connect to ARTPARK-IISc's public SraVaani demo. "
                "The Space may be asleep, busy or temporarily unavailable; try again shortly."
            ) from exc

        endpoints: list[tuple[str | None, int | None, dict[str, Any]]] = []
        named = api.get("named_endpoints", {}) if isinstance(api, dict) else {}
        unnamed = api.get("unnamed_endpoints", {}) if isinstance(api, dict) else {}
        if isinstance(named, dict):
            endpoints.extend((name, None, spec) for name, spec in named.items() if isinstance(spec, dict))
        if isinstance(unnamed, dict):
            endpoints.extend((None, int(index), spec) for index, spec in unnamed.items() if isinstance(spec, dict))

        candidates: list[tuple[int, str | None, int | None, dict[str, Any], int]] = []
        for name, index, spec in endpoints:
            parameters = spec.get("parameters", [])
            if not isinstance(parameters, list):
                continue
            audio_indexes = [
                i for i, parameter in enumerate(parameters)
                if isinstance(parameter, dict)
                and (
                    str(parameter.get("component", "")).lower() == "audio"
                    or "audio" in str(parameter.get("label", "")).lower()
                )
            ]
            if len(audio_indexes) != 1:
                continue
            returns = spec.get("returns", [])
            return_components = {
                str(item.get("component", "")).lower()
                for item in returns if isinstance(item, dict)
            } if isinstance(returns, list) else set()
            if return_components and not ({"textbox", "textarea", "markdown", "label"} & return_components):
                continue
            endpoint_name = str(name or "").lower()
            score = 10 if "transcrib" in endpoint_name else 5 if "predict" in endpoint_name else 0
            candidates.append((score, name, index, spec, audio_indexes[0]))

        if not candidates:
            raise SraVaaniProviderError(
                "The ARTPARK SraVaani Space does not expose a compatible audio-to-text API endpoint."
            )
        candidates.sort(key=lambda item: item[0], reverse=True)
        if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
            raise SraVaaniProviderError(
                "The ARTPARK SraVaani Space exposes multiple possible audio endpoints; "
                "its API needs to be reviewed before calling it."
            )

        _, endpoint_name, endpoint_index, spec, audio_index = candidates[0]
        args: list[Any] = []
        for index, parameter in enumerate(spec.get("parameters", [])):
            if index == audio_index:
                args.append(handle_file(audio_path))
            else:
                args.append(parameter.get("example_input"))

        try:
            if endpoint_name is not None:
                api_name = str(endpoint_name)
                if not api_name.startswith("/"):
                    api_name = f"/{api_name}"
                return client.predict(*args, api_name=api_name)
            return client.predict(*args, fn_index=endpoint_index)
        except Exception as exc:
            raise SraVaaniProviderError(
                "The SraVaani hosted demo could not process this recording. "
                "Try a shorter, clearer clip or open the official demo to check its status."
            ) from exc

    async def speech_to_text(
        self,
        filename: str,
        content_type: str,
        audio: bytes,
        language_code: str = "unknown",
    ) -> dict[str, Any]:
        if not audio:
            raise SraVaaniProviderError("Audio file is empty.")
        if len(audio) > 15 * 1024 * 1024:
            raise SraVaaniProviderError("Audio file exceeds the 15 MB upload limit.")

        suffix = _audio_suffix(filename, content_type)
        try:
            with tempfile.NamedTemporaryFile(prefix="bharatvoice-", suffix=suffix, delete=False) as handle:
                handle.write(audio)
                audio_path = handle.name
        except OSError as exc:
            raise SraVaaniProviderError("Could not prepare the recording for SraVaani.") from exc

        prediction_task = asyncio.create_task(
            asyncio.to_thread(self._predict_remote, self.space_id, audio_path)
        )
        timed_out = False
        try:
            result = await asyncio.wait_for(asyncio.shield(prediction_task), timeout=240.0)
        except asyncio.TimeoutError as exc:
            timed_out = True
            prediction_task.add_done_callback(
                lambda _task: Path(audio_path).unlink(missing_ok=True)
            )
            raise SraVaaniProviderError(
                "The SraVaani demo took too long to respond. It may be waking from sleep or handling a queue; try again."
            ) from exc
        finally:
            if not timed_out:
                try:
                    Path(audio_path).unlink(missing_ok=True)
                except OSError:
                    pass

        transcript, detected_language = _extract_transcript(result)
        if not transcript:
            raise SraVaaniProviderError(
                "SraVaani returned no transcript. Try a clearer recording or a supported language."
            )

        requested_language = _short_language_code(language_code)
        language_result = detected_language if detected_language != "unknown" else requested_language
        return {
            "transcript": transcript,
            "language_code": language_result,
            "language_probability": None,
            "language_detected": detected_language != "unknown",
            "provider": "SraVaani 1.0 · ARTPARK-IISc hosted demo",
            "mode": "transcribe",
            "notice": (
                "Language was reported by the hosted SraVaani demo."
                if detected_language != "unknown"
                else "SraVaani transcribed the clip. The hosted demo did not return a verified language label; "
                     "any displayed language is the one you selected."
            ),
        }
