from io import BytesIO

import fitz
from PIL import Image

from app.services import ocr


def _pdf_with_text(text: str | None = None) -> bytes:
    document = fitz.open()
    page = document.new_page()
    if text:
        page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def test_searchable_pdf_uses_its_embedded_text_without_tesseract(monkeypatch):
    monkeypatch.setattr(ocr, "available_ocr_languages", lambda: set())

    def unexpected_ocr(*args, **kwargs):
        raise AssertionError("Tesseract should not run for a searchable PDF")

    monkeypatch.setattr(ocr.pytesseract, "image_to_string", unexpected_ocr)
    source = "The newspaper reports a new public transport project today."
    result = ocr.extract_text(_pdf_with_text(source), "application/pdf", "en")

    assert source in result


def test_scanned_pdf_falls_back_to_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "available_ocr_languages", lambda: {"eng"})
    calls = {}

    def fake_ocr(image, lang, config):
        calls["mode"] = image.mode
        calls["language"] = lang
        calls["config"] = config
        return "Scanned newspaper text from the uploaded page."

    monkeypatch.setattr(ocr.pytesseract, "image_to_string", fake_ocr)
    result = ocr.extract_text(_pdf_with_text(), "application/pdf", "en")

    assert "Scanned newspaper text" in result
    assert calls["mode"] == "L"
    assert calls["language"] == "eng"
    assert "--psm 3" in calls["config"]


def test_uploaded_image_uses_the_selected_language_pack(monkeypatch):
    monkeypatch.setattr(ocr, "available_ocr_languages", lambda: {"ben"})
    image = Image.new("RGB", (900, 600), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    image.close()
    calls = {}

    def fake_ocr(prepared, lang, config):
        calls["mode"] = prepared.mode
        calls["language"] = lang
        return "বাংলা সংবাদপত্রের লেখা"

    monkeypatch.setattr(ocr.pytesseract, "image_to_string", fake_ocr)
    result = ocr.extract_text(buffer.getvalue(), "image/png", "bn")

    assert result == "বাংলা সংবাদপত্রের লেখা"
    assert calls == {"mode": "L", "language": "ben"}
