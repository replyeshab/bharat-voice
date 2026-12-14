import json
from types import SimpleNamespace

import fitz
import pytest
from PIL import Image

from app.services import local_ocr


def test_tesseract_language_routes_are_local_and_script_aware():
    assert local_ocr._tesseract_language("en") == "eng"
    assert local_ocr._tesseract_language("bn-IN") == "ben+eng"
    assert local_ocr._tesseract_language("hi") == "hin+eng"
    with pytest.raises(local_ocr.LocalOCRError, match="does not have an installed language mapping"):
        local_ocr._tesseract_language("unknown")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("বাংলা ভাষার লেখা এই অংশে যথেষ্ট অক্ষর আছে", "bn"),
        ("ગુજરાતી ભાષાનું આ પૂરતું લાંબું વાક્ય છે જે લખાણ ઓળખવા માટે છે", "gu"),
        ("This is a sufficiently long English sentence for script detection.", "en"),
    ],
)
def test_script_language_hint_uses_unicode_without_claiming_confidence(text, expected):
    assert local_ocr.detect_script_language(text) == expected


def test_script_detector_abstains_when_devanagari_cannot_distinguish_languages():
    text = "हिन्दी भाषा का यह पर्याप्त लंबा वाक्य है जो देवनागरी में लिखा है"
    assert local_ocr.detect_script_language(text) is None


def test_low_confidence_lines_are_separately_marked_for_human_review(monkeypatch):
    def fake_image_to_data(*args, **kwargs):
        return {
            "text": ["handwritten", "line"],
            "conf": ["31.0", "45.0"],
            "block_num": [1, 1],
            "par_num": [1, 1],
            "line_num": [1, 1],
            "left": [10, 100],
            "top": [20, 20],
            "width": [80, 30],
            "height": [20, 20],
        }

    monkeypatch.setattr(local_ocr.pytesseract, "image_to_data", fake_image_to_data)
    monkeypatch.setattr(local_ocr, "_handwriting_candidate", lambda *args: "candidate text")
    blocks, review = local_ocr._tesseract_blocks(Image.new("RGB", (400, 300)), "en", 1, max_handwriting_candidates=1)
    assert blocks[0]["text"] == "handwritten line"
    assert blocks[0]["needs_human_review"] is True
    assert blocks[0]["handwriting_transcription_candidate"] == "candidate text"
    assert blocks[0]["candidate_status"] == "unverified"
    assert review[0]["candidate_transcription"] == "candidate text"
    assert review[0]["status"] == "candidate_unverified"
    assert review[0]["detected_kind"] == "low_confidence_text"


def test_local_ocr_does_not_overwrite_original_text_with_handwriting_candidate():
    document = SimpleNamespace(
        ocr_structured=json.dumps({
            "review_regions": [{
                "page": 2,
                "region_id": "p2-line-1",
                "detected_kind": "low_confidence_text",
                "ocr_text": "origlnal OCR",
                "ocr_confidence": 0.31,
                "candidate_transcription": "original OCR",
                "status": "candidate_unverified",
            }]
        })
    )
    # This helper exposes the candidate as review metadata; it does not mutate OCR text.
    observations = asyncio_run(local_ocr.get_local_visual_observations(document))
    assert observations[0]["ocr_text"] == "origlnal OCR"
    assert observations[0]["observation"]["transcription"] == "original OCR"
    assert observations[0]["needs_human_review"] is True


def asyncio_run(coro):
    import asyncio
    return asyncio.run(coro)


def test_searchable_pdf_uses_its_native_text_layer_without_tesseract(monkeypatch):
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "A searchable document contains native text and no paid OCR.")
    content = pdf.tobytes()
    pdf.close()

    def no_ocr(*args, **kwargs):
        raise AssertionError("Tesseract should not run on a good native text layer.")

    monkeypatch.setattr(local_ocr.pytesseract, "image_to_data", no_ocr)
    result = local_ocr._extract_document_sync(
        content, "notes.pdf", "application/pdf", "en"
    )
    assert "searchable document contains native text" in result["text"]
    assert result["structure"]["remote_processing"] is False
    assert result["structure"]["pages"][0]["extraction_method"] == "embedded_pdf_text"
