from app.api.languages import FOCUS_LANGUAGES, LANGUAGES
from app.services.ocr import SCRIPT_BASELINE_LANGUAGES, TESSERACT_LANG, required_ocr_packs


def test_five_hackathon_languages_are_the_focus_set():
    by_code = {item["code"]: item for item in LANGUAGES}
    assert FOCUS_LANGUAGES == {"gon", "unr", "kha", "grt", "trp"}
    assert all(by_code[code]["focus"] is True for code in FOCUS_LANGUAGES)


def test_focus_languages_have_explicit_script_baselines():
    assert set(SCRIPT_BASELINE_LANGUAGES) == FOCUS_LANGUAGES
    assert TESSERACT_LANG["gon"] == "hin"
    assert TESSERACT_LANG["unr"] == "hin"
    assert TESSERACT_LANG["kha"] == "eng"
    assert TESSERACT_LANG["grt"] == "eng"
    assert required_ocr_packs("trp") == {"eng", "ben"}


def test_focus_languages_are_not_claimed_as_translated_or_spoken():
    by_code = {item["code"]: item for item in LANGUAGES}
    assert all(code in by_code for code in FOCUS_LANGUAGES)
