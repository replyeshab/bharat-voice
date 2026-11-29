from fastapi import APIRouter
from app.services.ocr import available_ocr_languages, TESSERACT_LANG
from app.core.config import settings

router = APIRouter(prefix="/languages", tags=["language capabilities"])

LANGUAGES = [
 {"code":"en","name":"English","native":"English","group":"major","indictrans2":True},
 {"code":"bn","name":"Bengali","native":"বাংলা","group":"major","indictrans2":True},
 {"code":"hi","name":"Hindi","native":"हिन्दी","group":"major","indictrans2":True},
 {"code":"as","name":"Assamese","native":"অসমীয়া","group":"northeast","indictrans2":True},
 {"code":"or","name":"Odia","native":"ଓଡ଼ିଆ","group":"major","indictrans2":True},
 {"code":"ta","name":"Tamil","native":"தமிழ்","group":"major","indictrans2":True},
 {"code":"te","name":"Telugu","native":"తెలుగు","group":"major","indictrans2":True},
 {"code":"brx","name":"Bodo","native":"बड़ो","group":"tribal","indictrans2":True},
 {"code":"sat","name":"Santali","native":"ᱥᱟᱱᱛᱟᱲᱤ","group":"tribal","indictrans2":True,"ecosystem_reference":"AdiVaani (external platform; not integrated)"},
 {"code":"gon","name":"Gondi","native":"गोंडी","group":"tribal","indictrans2":False,"ecosystem_reference":"AdiVaani (external platform; not integrated)"},
 {"code":"unr","name":"Mundari","native":"ᱢᱩᱱᱰᱟᱨᱤ","group":"tribal","indictrans2":False,"ecosystem_reference":"AdiVaani (external platform; not integrated)"},
 {"code":"kha","name":"Khasi","native":"Ka Khasi","group":"northeast","indictrans2":False},
 {"code":"grt","name":"Garo","native":"A·chik","group":"northeast","indictrans2":False,"ecosystem_reference":"AdiVaani (external platform; not integrated)"},
 {"code":"trp","name":"Kokborok","native":"ককবরক","group":"northeast","indictrans2":False,"ecosystem_reference":"AdiVaani (external platform; not integrated)"},
]

@router.get("")
async def list_languages():
    installed = available_ocr_languages()
    langs = []
    for item in LANGUAGES:
        tess = TESSERACT_LANG.get(item["code"])
        ocr_ready = bool(tess and tess in installed)
        langs.append({**item,
            "capabilities": {
                "ocr": {"status": "available" if ocr_ready else "not_configured", "provider": "Tesseract" if ocr_ready else None},
                "translation": {"status": "configured_unvalidated" if settings.bhashini_ready and item["indictrans2"] else ("provider_model_listed" if item["indictrans2"] else "research_required"), "provider": "BHASHINI / IndicTrans2" if item["indictrans2"] else None},
                "speech_recognition": {"status": "client_dependent", "provider": "Browser Speech API"},
                "text_to_speech": {"status": "client_dependent", "provider": "Browser Speech Synthesis"},
            }
        })
    return {"languages": langs, "note": "Capabilities are independent. 'Provider model listed' is not a guarantee of quality or production availability; verify model, script, dialect and licensing before launch."}
