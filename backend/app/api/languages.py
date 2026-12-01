from fastapi import APIRouter

from app.core.config import settings
from app.services.sarvam import (
    DETECTION_LANGUAGES,
    LANGUAGE_CODES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    TTS_LANGUAGES,
)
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
        supported_ocr_modes = ["document", "scene"] if code in GOOGLE_VISION_LANGUAGES else []
        ocr_modes = supported_ocr_modes if settings.google_vision_ready else []

        if ocr_modes:
            ocr_quality = (
                "mapped" if code in GOOGLE_VISION_MAPPED_LANGUAGES
                else "experimental" if code in GOOGLE_VISION_EXPERIMENTAL_LANGUAGES
                else "supported"
            )
            ocr_capability = {
                "status": "available",
                "provider": "Google Cloud Vision",
                "quality": ocr_quality,
                "modes": ocr_modes,
                "supported_modes": supported_ocr_modes,
                "note": (
                    "Google Vision maps this language to a general Latin model; accuracy may be lower."
                    if code in GOOGLE_VISION_MAPPED_LANGUAGES
                    else "Google Vision document and scene text recognition are configured. Review names, numbers and low-resolution text."
                ),
            }
        elif supported_ocr_modes:
            ocr_capability = {
                "status": "provider_available_unconfigured",
                "provider": "Google Cloud Vision",
                "modes": [],
                "supported_modes": supported_ocr_modes,
                "note": "Add GOOGLE_CLOUD_VISION_API_KEY to the backend environment to enable Google Vision OCR.",
            }
        else:
            ocr_capability = {
                "status": "research_required",
                "provider": None,
                "modes": [],
                "supported_modes": [],
                "note": (
                    "Google Cloud Vision does not list this language/script in its OCR language support table. "
                    "Do not assume that a related script baseline is equivalent."
                ),
            }

        # Do not claim Sarvam supports the five research-focus languages. The current
        # integrated Sarvam route does not include them.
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
            "Google Cloud Vision is the only OCR provider. Document mode uses DOCUMENT_TEXT_DETECTION; scene mode uses TEXT_DETECTION. "
            "Khasi is mapped to Google's Latin recognition model and should be treated as lower-confidence. "
            "Gondi, Mundari, Garo, Kokborok and Santali are not listed by Google in its OCR language support table. "
            "Translation, speech recognition and TTS are separate capabilities and continue to use their configured language services."
        ),
    }
