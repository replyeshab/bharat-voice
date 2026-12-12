from fastapi import APIRouter

from app.core.config import settings
from app.services.sarvam import (
    DETECTION_LANGUAGES,
    LANGUAGE_CODES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    TTS_LANGUAGES,
)
from app.services.bodhan import (
    BODHAN_OCR_LANGUAGES,
    BODHAN_TTS_LANGUAGES,
    BODHAN_TTS_PREVIEW_LANGUAGES,
)
from app.services.sravaani import SUPPORTED_LANGUAGE_CODES as SRAVAANI_LANGUAGE_CODES
from app.services.google_vision import (
    GOOGLE_VISION_EXPERIMENTAL_LANGUAGES,
    GOOGLE_VISION_LANGUAGES,
    GOOGLE_VISION_MAPPED_LANGUAGES,
)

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
        google_supported_modes = ["document", "scene"] if code in GOOGLE_VISION_LANGUAGES else []
        bodhan_supported_modes = ["document"] if code in BODHAN_OCR_LANGUAGES else []
        google_configured = bool(settings.google_vision_ready)
        bodhan_configured = bool(settings.bodhan_api_key)
        sarvam_vision_supported = code in LANGUAGE_CODES
        sarvam_vision_configured = bool(settings.sarvam_ready)
        provider_options = {
            "sarvam_vision": {
                "supported": sarvam_vision_supported,
                "configured": sarvam_vision_configured,
                "modes": ["document"] if sarvam_vision_supported else [],
            },
            "google_vision": {
                "supported": bool(google_supported_modes),
                "configured": google_configured,
                "modes": google_supported_modes,
            },
            "bodhan_indic_ocr": {
                "supported": bool(bodhan_supported_modes),
                "configured": bodhan_configured,
                "modes": bodhan_supported_modes,
            },
        }
        configured_modes = set()
        supported_modes = set()
        if sarvam_vision_supported:
            supported_modes.add("document")
            if sarvam_vision_configured:
                configured_modes.add("document")
        if google_supported_modes:
            supported_modes.update(google_supported_modes)
            if google_configured:
                configured_modes.update(google_supported_modes)
        if bodhan_supported_modes:
            supported_modes.update(bodhan_supported_modes)
            if bodhan_configured:
                configured_modes.update(bodhan_supported_modes)

        configured_providers = [
            name for name, option in provider_options.items()
            if option["supported"] and option["configured"]
        ]
        supported_providers = [
            name for name, option in provider_options.items()
            if option["supported"]
        ]
        if configured_modes:
            ocr_quality = (
                "mapped" if code in GOOGLE_VISION_MAPPED_LANGUAGES
                else "experimental" if code in GOOGLE_VISION_EXPERIMENTAL_LANGUAGES
                else "supported"
            )
            provider_names = {
                "sarvam_vision": "Sarvam Vision Document AI",
                "google_vision": "Google Cloud Vision",
                "bodhan_indic_ocr": "Bodhan IndicOCR",
            }
            ocr_capability = {
                "status": "available",
                "provider": " + ".join(provider_names[name] for name in configured_providers),
                "quality": ocr_quality,
                "modes": sorted(configured_modes),
                "supported_modes": sorted(supported_modes),
                "providers": provider_options,
                "note": (
                    "Sarvam Vision preserves page layout, reading order and bounding boxes; image-region descriptions are model interpretations and require review. Google Vision and Bodhan remain alternatives where listed."
                    if sarvam_vision_configured and len(configured_providers) == 1
                    else "Bodhan IndicOCR is an optional metered cloud API; Google Vision is also available where listed. Review names, numbers and reading order."
                    if len(configured_providers) > 1
                    else "Bodhan IndicOCR is an optional metered hosted API. Review names, numbers and reading order."
                    if configured_providers == ["bodhan_indic_ocr"]
                    else "Google Vision document and scene text recognition are configured. Review names, numbers and low-resolution text."
                ),
            }
        elif supported_providers:
            provider_names = {
                "sarvam_vision": "Sarvam Vision Document AI",
                "google_vision": "Google Cloud Vision",
                "bodhan_indic_ocr": "Bodhan IndicOCR",
            }
            ocr_capability = {
                "status": "provider_available_unconfigured",
                "provider": " + ".join(provider_names[name] for name in supported_providers),
                "modes": [],
                "supported_modes": sorted(supported_modes),
                "providers": provider_options,
                "note": "Add the API key for Google Vision or Bodhan to enable the corresponding OCR provider. Bodhan is metered after its starter credit.",
            }
        else:
            ocr_capability = {
                "status": "research_required",
                "provider": None,
                "modes": [],
                "supported_modes": [],
                "providers": provider_options,
                "note": (
                    "Neither Google Vision nor Bodhan IndicOCR lists this language/script in its OCR language coverage. "
                    "Do not assume that a related script baseline is equivalent."
                ),
            }

        if code in FOCUS_LANGUAGES:
            translation = {
                "status": "research_required",
                "provider": None,
                "quality": "research",
                "note": "No validated translation model is integrated for this focus language yet.",
            }
        else:
            translation = _provider_capability(
                code in TRANSLATION_LANGUAGES,
                settings.sarvam_ready,
                "Sarvam Translate",
            )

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

        if code in FOCUS_LANGUAGES:
            detection = {
                "status": "research_required",
                "provider": None,
                "quality": "research",
            }
        else:
            detection = _provider_capability(
                code in DETECTION_LANGUAGES,
                settings.sarvam_ready,
                "Sarvam Text-LID",
            )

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
            "Google Cloud Vision supports document and scene OCR; Bodhan IndicOCR is an optional metered document-OCR provider that processes PDF pages separately. "
            "Khasi is mapped to Google's Latin recognition model and should be treated as lower-confidence. "
            "Bodhan lists scheduled Indian languages including Manipuri, Bodo and Santali; neither provider should be assumed to support Gondi, Mundari, Garo or Kokborok OCR. "
            "Translation, speech recognition and TTS are separate capabilities and continue to use their configured language services."
        ),
    }
