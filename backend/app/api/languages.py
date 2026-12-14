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
    BODHAN_TTS_LANGUAGES,
    BODHAN_TTS_PREVIEW_LANGUAGES,
)
from app.services.local_ocr import TESSERACT_LANGUAGES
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
        local_ocr_supported = code in TESSERACT_LANGUAGES
        script_baseline = code in {"gon", "unr", "kha", "grt", "trp", "as", "ne"}
        local_provider_options = {
            "local_tesseract": {
                "supported": local_ocr_supported,
                "configured": True,
                "modes": ["document"] if local_ocr_supported else [],
                "quality": "experimental" if script_baseline else "supported",
            }
        }
        ocr_capability = {
            "status": "available" if local_ocr_supported else "research_required",
            "provider": "Tesseract OCR (local, offline)" if local_ocr_supported else None,
            "quality": "experimental" if script_baseline else "supported" if local_ocr_supported else "research",
            "modes": ["document"] if local_ocr_supported else [],
            "supported_modes": ["document"] if local_ocr_supported else [],
            "providers": local_provider_options,
            "note": (
            "Document OCR uses local Tesseract with the language data installed in the backend image; no hosted OCR API is called. "
            "Some regional scripts use a script-compatible baseline and must be checked carefully against the source image. "
            "Unsupported scripts are reported as unavailable rather than silently routed to a paid provider. "
            "Translation, speech recognition and TTS remain separate product capabilities."

        ),
    }
