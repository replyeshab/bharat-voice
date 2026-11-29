from app.core.config import settings
from app.services.ocr import TESSERACT_LANG, available_ocr_languages
from app.services.sarvam import (
    DETECTION_LANGUAGES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    TTS_LANGUAGES,
)
from fastapi import APIRouter

router = APIRouter(prefix="/languages", tags=["language capabilities"])

LANGUAGES = [
    {"code": "en", "name": "English", "native": "English", "group": "major", "indictrans2": True},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "group": "major", "indictrans2": True},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "group": "major", "indictrans2": True},
    {"code": "as", "name": "Assamese", "native": "অসমীয়া", "group": "northeast", "indictrans2": True},
    {"code": "or", "name": "Odia", "native": "ଓଡ଼ିଆ", "group": "major", "indictrans2": True},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "group": "major", "indictrans2": True},
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "group": "major", "indictrans2": True},
    {"code": "brx", "name": "Bodo", "native": "बड़ो", "group": "tribal", "indictrans2": True},
    {"code": "sat", "name": "Santali", "native": "ᱥᱟᱱᱛᱟᱲᱤ", "group": "tribal", "indictrans2": True, "ecosystem_reference": "AdiVaani (external platform; not integrated)"},
    {"code": "gon", "name": "Gondi", "native": "गोंडी", "group": "tribal", "indictrans2": False, "ecosystem_reference": "AdiVaani (external platform; not integrated)"},
    {"code": "unr", "name": "Mundari", "native": "ᱢᱩᱱᱰᱟᱨᱤ", "group": "tribal", "indictrans2": False, "ecosystem_reference": "AdiVaani (external platform; not integrated)"},
    {"code": "kha", "name": "Khasi", "native": "Ka Khasi", "group": "northeast", "indictrans2": False},
    {"code": "grt", "name": "Garo", "native": "A·chik", "group": "northeast", "indictrans2": False, "ecosystem_reference": "AdiVaani (external platform; not integrated)"},
    {"code": "trp", "name": "Kokborok", "native": "ককবরক", "group": "northeast", "indictrans2": False},
]


def _capability(supported: bool, configured: bool, provider: str | None, unsupported: str = "research_required"):
    if not supported:
        return {"status": unsupported, "provider": None}
    if not configured:
        return {"status": "provider_available_unconfigured", "provider": provider}
    return {"status": "configured_unvalidated", "provider": provider}


@router.get("")
async def list_languages():
    installed = available_ocr_languages()
    langs = []
    for item in LANGUAGES:
        code = item["code"]
        tess = TESSERACT_LANG.get(code)
        ocr_ready = bool(tess and tess in installed)
        langs.append({
            **item,
            "capabilities": {
                "ocr": {
                    "status": "available" if ocr_ready else "not_configured",
                    "provider": "Tesseract" if ocr_ready else None,
                },
                "translation": _capability(
                    code in TRANSLATION_LANGUAGES, settings.sarvam_ready, "Sarvam Translate"
                ),
                "speech_recognition": _capability(
                    code in SPEECH_LANGUAGES, settings.sarvam_ready, "Sarvam Saaras v3"
                ),
                "text_to_speech": _capability(
                    code in TTS_LANGUAGES, settings.sarvam_ready, "Sarvam Bulbul v3"
                ),
                "language_detection": _capability(
                    code in DETECTION_LANGUAGES, settings.sarvam_ready, "Sarvam Text-LID"
                ),
            },
        })
    return {
        "languages": langs,
        "note": (
            "Sarvam Translate and Saaras list Bodo and Santali. Bulbul TTS and text-LID have narrower coverage. "
            "Gondi, Mundari, Khasi, Garo and Kokborok require separately validated model routes. "
            "Configured means credentials exist; it does not mean the language has been quality-validated."
        ),
    }
