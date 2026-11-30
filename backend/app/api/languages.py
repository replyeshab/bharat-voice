from fastapi import APIRouter

from app.core.config import settings
from app.services.ocr import (
    SCRIPT_BASELINE_LANGUAGES,
    TESSERACT_LANG,
    available_ocr_languages,
    required_ocr_packs,
)
from app.services.sarvam import (
    DETECTION_LANGUAGES,
    LANGUAGE_CODES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    TTS_LANGUAGES,
)
from app.services.google_vision import (
    GOOGLE_SCENE_EXPERIMENTAL_LANGUAGES,
    GOOGLE_SCENE_LANGUAGES,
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
    installed = available_ocr_languages()
    langs = []
    for item in LANGUAGES:
        code = item["code"]
        packs = required_ocr_packs(code) if code in TESSERACT_LANG else set()
        missing = packs - installed
        is_script_baseline = code in SCRIPT_BASELINE_LANGUAGES
        ocr_ready = code in TESSERACT_LANG and not missing
        supported_ocr_modes: list[str] = []
        if code in TESSERACT_LANG:
            supported_ocr_modes.append("local")
        if code in LANGUAGE_CODES:
            supported_ocr_modes.append("enhanced")
        if code in GOOGLE_SCENE_LANGUAGES:
            supported_ocr_modes.append("scene")

        ocr_modes: list[str] = []
        if ocr_ready:
            ocr_modes.append("local")
        if code in LANGUAGE_CODES and settings.sarvam_ready:
            ocr_modes.append("enhanced")
        if code in GOOGLE_SCENE_LANGUAGES and settings.google_vision_ready:
            ocr_modes.append("scene")

        if ocr_modes:
            providers = []
            if "local" in ocr_modes:
                providers.append("Tesseract")
            if "enhanced" in ocr_modes:
                providers.append("Sarvam Vision")
            if "scene" in ocr_modes:
                providers.append("Google Cloud Vision")
            quality = (
                "experimental"
                if is_script_baseline or code in GOOGLE_SCENE_EXPERIMENTAL_LANGUAGES or "enhanced" in ocr_modes or "scene" in ocr_modes
                else "validated"
            )
            ocr_capability = {
                "status": "available",
                "provider": " + ".join(providers),
                "quality": quality,
                "modes": ocr_modes,
                "supported_modes": supported_ocr_modes,
                "note": (
                    "Scene OCR uses Google Cloud Vision TEXT_DETECTION for sparse text in posters, "
                    "labels and signboards; document OCR uses Sarvam Parse for dense pages. "
                    "Review output before sharing."
                    if "scene" in ocr_modes or "enhanced" in ocr_modes
                    else SCRIPT_BASELINE_LANGUAGES.get(code, "Installed Tesseract language pack.")
                ),
            }
        elif code in LANGUAGE_CODES and settings.sarvam_ready:
            # Defensive fallback: Sarvam can parse documents even without a local traineddata pack.
            ocr_capability = {
                "status": "available",
                "provider": "Sarvam Vision",
                "quality": "experimental",
                "modes": ["enhanced"],
                "supported_modes": supported_ocr_modes,
                "note": "Sarvam Vision Parse is available for this document language and may consume paid API credits.",
            }
        elif code in LANGUAGE_CODES:
            missing_note = (
                " Local Tesseract packs missing: " + ", ".join(sorted(missing)) + "."
                if packs and missing else ""
            )
            ocr_capability = {
                "status": "provider_available_unconfigured",
                "provider": "Sarvam Vision",
                "modes": [],
                "supported_modes": supported_ocr_modes,
                "note": "Enhanced document OCR is supported but requires SARVAM_API_KEY." + missing_note,
            }
        elif packs:
            ocr_capability = {
                "status": "not_configured",
                "provider": None,
                "modes": [],
                "supported_modes": supported_ocr_modes,
                "note": "Required Tesseract packs missing: " + ", ".join(sorted(missing)),
            }
        elif code in GOOGLE_SCENE_LANGUAGES:
            ocr_capability = {
                "status": "provider_available_unconfigured",
                "provider": "Google Cloud Vision",
                "modes": [],
                "supported_modes": supported_ocr_modes,
                "note": "Scene-text OCR is supported but requires GOOGLE_CLOUD_VISION_API_KEY.",
            }
        else:
            ocr_capability = {
                "status": "not_configured",
                "provider": None,
                "modes": [],
                "supported_modes": supported_ocr_modes,
                "note": "No OCR route configured for this language.",
            }

        # Do not claim Sarvam supports the five focus languages. The current
        # integrated Sarvam route explicitly excludes them.
        if code in FOCUS_LANGUAGES:
            translation = {"status": "research_required", "provider": None, "quality": "research",
                           "note": "No validated translation model is integrated for this focus language yet."}
            speech = {"status": "research_required", "provider": None, "quality": "research"}
            tts = {"status": "research_required", "provider": None, "quality": "research"}
            detection = {"status": "research_required", "provider": None, "quality": "research"}
        else:
            translation = _provider_capability(code in TRANSLATION_LANGUAGES, settings.sarvam_ready, "Sarvam Translate")
            speech = _provider_capability(code in SPEECH_LANGUAGES, settings.sarvam_ready, "Sarvam Saaras v4")
            tts = _provider_capability(code in TTS_LANGUAGES, settings.sarvam_ready, "Sarvam Bulbul")
            detection = _provider_capability(code in DETECTION_LANGUAGES, settings.sarvam_ready, "Sarvam Text-LID")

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
            "The five hackathon focus languages are Gondi, Mundari, Khasi, Garo and Kokborok. "
            "Their current OCR route is script-level Tesseract baseline and must be reviewed; it is not a language-finetuned model. "
            "Translation, ASR and TTS for those five are marked research_required until separately trained/integrated and evaluated. "
            "Sarvam is retained only for language codes its own service map supports."
        ),
    }
