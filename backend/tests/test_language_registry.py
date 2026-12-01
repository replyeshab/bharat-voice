from app.api.languages import FOCUS_LANGUAGES, LANGUAGES
from app.services.google_vision import GOOGLE_VISION_LANGUAGES, GOOGLE_VISION_MAPPED_LANGUAGES
from app.services.sarvam import SPEECH_LANGUAGES, TRANSLATION_LANGUAGES, TTS_LANGUAGES


def test_five_hackathon_languages_are_the_focus_set():
    by_code = {item["code"]: item for item in LANGUAGES}
    assert FOCUS_LANGUAGES == {"gon", "unr", "kha", "grt", "trp"}
    assert all(by_code[code]["focus"] is True for code in FOCUS_LANGUAGES)


def test_google_vision_language_coverage_is_explicit():
    # Khasi is mapped to a generic Latin recognition model, not a Khasi-finetuned model.
    assert "kha" in GOOGLE_VISION_LANGUAGES
    assert GOOGLE_VISION_MAPPED_LANGUAGES == {"kha"}
    # Google Vision does not list these focus languages in its OCR language table.
    assert {"gon", "unr", "grt", "trp"} .isdisjoint(GOOGLE_VISION_LANGUAGES)


def test_focus_languages_are_not_claimed_as_translated_or_spoken():
    assert {"gon", "unr", "kha", "grt", "trp"}.isdisjoint(TRANSLATION_LANGUAGES)
    assert {"gon", "unr", "kha", "grt", "trp"}.isdisjoint(SPEECH_LANGUAGES)


def test_northeast_speech_and_translation_coverage_is_explicit():
    # Saaras v4 and Sarvam Translate cover Assamese, Bodo and Manipuri.
    northeast_languages = {"as", "brx", "mni"}
    assert northeast_languages <= SPEECH_LANGUAGES
    assert northeast_languages <= TRANSLATION_LANGUAGES
    # Bulbul v3 does not cover these languages; playback needs another voice route.
    assert northeast_languages.isdisjoint(TTS_LANGUAGES)


def test_santali_is_available_for_speech_and_translation_but_not_bulbul_tts():
    assert "sat" in SPEECH_LANGUAGES
    assert "sat" in TRANSLATION_LANGUAGES
    assert "sat" not in TTS_LANGUAGES
