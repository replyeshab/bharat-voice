from pathlib import Path

from fastapi import APIRouter

from app.core.config import settings
from app.services.sarvam import (
    DETECTION_LANGUAGES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    TTS_LANGUAGES,
)
from app.services.bodhan import (
    BODHAN_TTS_LANGUAGES,
    BODHAN_TTS_PREVIEW_LANGUAGES,
)
from app.services.local_document_parser import PRINTED_OCR_LANGUAGES
from app.services.model_artifacts import is_model_artifact_configured, is_model_artifact_ready
from app.services.local_translation import LANGUAGE_TAGS as LOCAL_TRANSLATION_LANGUAGES
from app.services.sravaani import SUPPORTED_LANGUAGE_CODES as SRAVAANI_LANGUAGE_CODES

router = APIRouter(prefix="/languages", tags=["language capabilities"])

# Five hackathon focus languages. Script-level OCR is available as an initial
# baseline, but translation/ASR/TTS need separately validated models.
FOCUS_LANGUAGES = {"gon", "unr", "kha", "grt", "trp"}

LANGUAGES = [
    {"code": "gon", "name": "Gondi", "native": "गोंडी", "script": "Devanagari baseline; Gunjala/Masaram not included", "group": "tribal", "focus": True},
    {"code": "unr", "name": "Mundari", "native": "मुंडारी", "script": "Devanagari baseline", "group": "tribal", "focus": True},
    {"code": "kha", "name": "Khasi", "native": "Ka Khasi", "script": "Latin baseline", "group": "northeast", "focus": True},
    {"code": "grt", "name": "Garo", "native": "A·chik", "script": "Latin baseline", "group": "northeast", "focus": True},
    {"code": "trp", "name": "Kokborok", "native": "Kokborok", "script": "Latin + Bengali baseline", "group": "northeast", "focus": True},
    {"code": "en", "name": "English", "native": "English", "script": "Latin", "group": "major"},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "script": "Bengali", "group": "major"},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "script": "Devanagari", "group": "major"},
    {"code": "as", "name": "Assamese", "native": "অসমীয়া", "script": "Bengali-Assamese", "group": "northeast"},
    {"code": "or", "name": "Odia", "native": "ଓଡ଼ିଆ", "script": "Odia", "group": "major"},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "script": "Tamil", "group": "major"},
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "script": "Telugu", "group": "major"},
    {"code": "brx", "name": "Bodo", "native": "बड़ो", "script": "Devanagari", "group": "tribal"},
    {"code": "sat", "name": "Santali", "native": "ᱥᱟᱱᱛᱟᱲᱤ", "script": "Ol Chiki", "group": "tribal"},
    {"code": "gu", "name": "Gujarati", "native": "ગુજરાતી", "script": "Gujarati", "group": "major"},
    {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "script": "Kannada", "group": "major"},
    {"code": "ml", "name": "Malayalam", "native": "മലയാളം", "script": "Malayalam", "group": "major"},
    {"code": "mr", "name": "Marathi", "native": "मराठी", "script": "Devanagari", "group": "major"},
    {"code": "pa", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "script": "Gurmukhi", "group": "major"},
    {"code": "doi", "name": "Dogri", "native": "डोगरी", "script": "Devanagari", "group": "major"},
    {"code": "kok", "name": "Konkani", "native": "कोंकणी", "script": "Devanagari", "group": "major"},
    {"code": "ks", "name": "Kashmiri", "native": "कॉशुर", "script": "Perso-Arabic/Devanagari", "group": "major"},
    {"code": "mai", "name": "Maithili", "native": "मैथिली", "script": "Devanagari", "group": "major"},
    {"code": "mni", "name": "Manipuri", "native": "ꯃꯤꯇꯩꯂꯣꯟ", "script": "Meitei Mayek", "group": "northeast"},
    {"code": "ne", "name": "Nepali", "native": "नेपाली", "script": "Devanagari", "group": "major"},
    {"code": "sa", "name": "Sanskrit", "native": "संस्कृतम्", "script": "Devanagari", "group": "major"},
    {"code": "sd", "name": "Sindhi", "native": "سنڌي", "script": "Perso-Arabic", "group": "major"},
    {"code": "ur", "name": "Urdu", "native": "اردو", "script": "Perso-Arabic", "group": "major"},
]


def _provider_capability(supported: bool, provider_ready: bool, provider: str):
    if not supported:
        return {"status": "research_required", "provider": None, "quality": "research"}
    if not provider_ready:
        return {"status": "provider_available_unconfigured", "provider": provider}
    return {"status": "configured_unvalidated", "provider": provider, "quality": "experimental"}


@router.get("")
async def list_languages():
    langs = []
    for item in LANGUAGES:
        code = item["code"]
        local_ocr_supported = code in PRINTED_OCR_LANGUAGES
        parser_model_path = getattr(settings, "document_parser_model_path", None)
        parser_path = Path(parser_model_path or "").expanduser()
        vision_model_path = getattr(settings, "local_vision_model_path", None)
        vision_path = Path(vision_model_path or "").expanduser()
        parser_ready = (
            parser_path.is_dir()
            and (parser_path / "layout").is_dir()
            and (parser_path / "vl_rec").is_dir()
        ) if parser_model_path else is_model_artifact_ready("document_parser")
        vision_ready = (
            vision_path.is_dir()
            and (vision_path / "config.json").is_file()
            and (
                any(vision_path.glob("*.safetensors"))
                or any(vision_path.glob("*.safetensors.index.json"))
                or any(vision_path.glob("pytorch_model*.bin"))
            )
        ) if vision_model_path else is_model_artifact_ready("local_vision")
        parser_configured = parser_ready and vision_ready
        local_provider_options = {
            "paddleocr_vl_1_8": {
                "supported": local_ocr_supported,
                "configured": parser_configured,
                "modes": ["document"] if local_ocr_supported else [],
                "quality": "experimental" if local_ocr_supported else "research",
            }
        }
        ocr_capability = {
            "status": (
                "available"
                if local_ocr_supported and parser_configured
                else "model_required"
                if local_ocr_supported
                else "research_required"
            ),
            "provider": "PaddleOCR-VL 1.8 + local Qwen visual model" if local_ocr_supported else None,
            "quality": "experimental" if local_ocr_supported else "research",
            "modes": ["document"] if local_ocr_supported else [],
            "supported_modes": ["document"] if local_ocr_supported else [],
            "handwriting": {
                "status": "integrated_experimental" if local_ocr_supported else "research_required",
                "note": "Handwriting quality is not yet validated for every listed language or script."
            },
            "providers": local_provider_options,
            "note": (
                "Document OCR, handwriting, formulas, tables, charts and visual-region routing use the mandatory local PaddleOCR-VL and local vision bundles. "
                "The worker refuses readiness when required bundles or runtimes are missing; no hosted OCR fallback is used. "
                "Exact-language detection abstains on ambiguous shared scripts and may request confirmation. "
                "Per-language handwriting and chart/diagram accuracy must be validated against source images."
            ),
        }

        local_translation_supported = code in LOCAL_TRANSLATION_LANGUAGES
        configured_model_root = getattr(settings, "indictrans2_model_root", None)
        model_root = Path(configured_model_root or "").expanduser()
        local_model_present = all(
            (model_root / family).is_dir()
            for family in ("en-indic", "indic-en", "indic-indic")
        ) if configured_model_root else is_model_artifact_ready("indictrans2")
        b2_artifact_configured = is_model_artifact_configured("indictrans2")
        translation = {
            "status": (
                "available"
                if local_translation_supported and local_model_present
                else "model_configured_pending_download"
                if local_translation_supported and b2_artifact_configured
                else "model_required"
                if local_translation_supported
                else "research_required"
            ),
            "provider": "IndicTrans2 (local, offline)" if local_translation_supported else None,
            "configured": bool(local_model_present or b2_artifact_configured),
            "quality": "experimental" if local_translation_supported else "research",
            "paid_api_used": False,
            "note": (
                "Translation runs locally with IndicTrans2. Provision the private B2 model archive and enable the local-translation build extra before use."
                if local_translation_supported and not local_model_present
                else "Translation runs locally with the provisioned IndicTrans2 model; no hosted translation API is called."
                if local_translation_supported
                else "No validated free local translation model is integrated for this language."
            ),
        }

        sarvam_speech_supported = code in SPEECH_LANGUAGES
        sravaani_speech_supported = code in SRAVAANI_LANGUAGE_CODES
        sravaani_configured = bool(settings.sravaani_space_id)
        speech_providers = {
            "sarvam_saaras": {
                "supported": sarvam_speech_supported,
                "configured": bool(settings.sarvam_ready),
                "quality": "supported" if sarvam_speech_supported else "research",
            },
            "sravaani": {
                "supported": sravaani_speech_supported,
                "configured": sravaani_configured,
                "quality": "experimental" if sravaani_speech_supported else "research",
            },
        }
        enabled_speech = [
            name for name, provider in speech_providers.items()
            if provider["supported"] and provider["configured"]
        ]
        listed_speech = [
            name for name, provider in speech_providers.items() if provider["supported"]
        ]
        speech_provider_names = {
            "sarvam_saaras": "Sarvam Saaras v4",
            "sravaani": "ARTPARK-IISc SraVaani 1.0",
        }
        speech = {
            "status": "available" if enabled_speech else "provider_available_unconfigured" if listed_speech else "research_required",
            "provider": " + ".join(speech_provider_names[name] for name in enabled_speech or listed_speech) or None,
            "quality": "experimental" if "sravaani" in enabled_speech and not sarvam_speech_supported else "supported" if enabled_speech else "research",
            "providers": speech_providers,
            "note": (
                "SraVaani is an experimental community ASR route. Review transcripts with fluent speakers; accuracy varies by language and recording conditions."
                if sravaani_speech_supported
                else "No integrated speech-recognition provider currently lists this language."
            ),
        }

        sarvam_tts_supported = code in TTS_LANGUAGES
        bodhan_tts_supported = code in BODHAN_TTS_LANGUAGES
        bodhan_tts_configured = bool(settings.bodhan_api_key)
        tts_providers = {
            "sarvam_bulbul": {
                "supported": sarvam_tts_supported,
                "configured": bool(settings.sarvam_ready),
                "quality": "supported" if sarvam_tts_supported else "research",
            },
            "bodhan_indic_speak": {
                "supported": bodhan_tts_supported,
                "configured": bodhan_tts_configured,
                "quality": (
                    "preview" if code in BODHAN_TTS_PREVIEW_LANGUAGES else "supported"
                ) if bodhan_tts_supported else "research",
            },
        }
        enabled_tts = [
            name for name, provider in tts_providers.items()
            if provider["supported"] and provider["configured"]
        ]
        listed_tts = [
            name for name, provider in tts_providers.items() if provider["supported"]
        ]
        tts_provider_names = {
            "sarvam_bulbul": "Sarvam Bulbul v3",
            "bodhan_indic_speak": "Bodhan Indic-Speak",
        }
        tts = {
            "status": "available" if enabled_tts else "provider_available_unconfigured" if listed_tts else "research_required",
            "provider": " + ".join(tts_provider_names[name] for name in enabled_tts or listed_tts) or None,
            "quality": "experimental" if bodhan_tts_supported and code in BODHAN_TTS_PREVIEW_LANGUAGES else "supported" if listed_tts else "research",
            "providers": tts_providers,
            "note": (
                "Bodhan Indic-Speak lists this language as preview quality; verify pronunciation with fluent speakers. API usage consumes credits."
                if bodhan_tts_supported and code in BODHAN_TTS_PREVIEW_LANGUAGES
                else "Bodhan Indic-Speak is an optional metered hosted TTS API; starter credit is limited."
                if bodhan_tts_supported
                else "Sarvam Bulbul provides server-side speech for this language."
                if sarvam_tts_supported
                else "No integrated server-side TTS provider currently lists this language."
            ),
        }

        detection = {
            "status": "local_language_identification_available" if code in PRINTED_OCR_LANGUAGES else "research_required",
            "provider": "Local Unicode script + Lingua language identification" if code in PRINTED_OCR_LANGUAGES else None,
            "quality": "experimental",
            "paid_api_used": False,
            "note": (
                "Language identification runs locally. Shared scripts such as Devanagari, Bengali-Assamese and Arabic-derived writing require confirmation unless the local text-language classifier has sufficient independent evidence."
                if code in PRINTED_OCR_LANGUAGES else
                "No validated local language identification route is currently advertised for this language."
            ),
        }

        langs.append({
            **item,
            "capabilities": {
                "ocr": ocr_capability,
                "translation": translation,
                "speech_recognition": speech,
                "text_to_speech": tts,
                "language_detection": detection,
            },
        })

    return {
        "languages": langs,
        "note": (
            "Document OCR and multimodal layout parsing use the required local PaddleOCR-VL 1.8 and local Qwen visual bundles. "
            "Handwriting, formula, chart and diagram quality remains experimental until evaluated per language and document type. "
            "Missing model bundles block worker readiness; there is no paid OCR or AI inference fallback. "
            "Translation uses local IndicTrans2. Speech recognition and TTS are separate product capabilities."
        ),
    }
