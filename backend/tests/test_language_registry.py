from app.api.languages import LANGUAGES


def test_low_resource_languages_are_not_promoted_to_ocr_without_pack():
    by_code = {item["code"]: item for item in LANGUAGES}
    assert by_code["sat"]["indictrans2"] is True
    assert by_code["gon"]["indictrans2"] is False
    assert by_code["kha"]["indictrans2"] is False
    # Provider/model ecosystem evidence is separate from a configured OCR capability.
    assert by_code["gon"]["ecosystem_reference"].startswith("AdiVaani")
