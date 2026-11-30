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
        if code == "sat":
            ocr_capability = {
                "status": "available" if settings.sarvam_ready else "provider_available_unconfigured",
                "provider": "Sarvam Vision",
                "quality": "experimental",
                "note": (
                    "Ol Chiki OCR is available through Sarvam Vision Parse. It may consume paid API credits; "
                    "the scan screen asks for confirmation before submitting a document."
                    if settings.sarvam_ready
                    else "Santali (Ol Chiki) OCR uses Sarvam Vision Parse and requires SARVAM_API_KEY."
                ),
            }
        elif ocr_ready:
            ocr_capability = {
                "status": "available",
                "provider": "Tesseract",
                "quality": "experimental" if is_script_baseline else "validated",
                "note": SCRIPT_BASELINE_LANGUAGES.get(code, "Installed Tesseract language pack."),
            }
        elif code in LANGUAGE_CODES:
            ocr_capability = {
                "status": "available" if settings.sarvam_ready else "provider_available_unconfigured",
                "provider": "Sarvam Vision",
                "quality": "experimental",
                "note": (
                    "Enhanced OCR is available through Sarvam Vision Parse and may consume paid API credits."
                    if settings.sarvam_ready
                    else "Enhanced OCR is supported through Sarvam Vision Parse but requires SARVAM_API_KEY."
                ),
            }
        else:
            ocr_capability = {
                "status": "not_configured",
                "provider": None,
                "note": "Required Tesseract packs missing: " + ", ".join(sorted(missing)) if packs else "No OCR route configured.",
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
