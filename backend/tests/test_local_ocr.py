import json
from types import SimpleNamespace

import fitz
import pytest
from PIL import Image

from app.services import local_ocr



@pytest.mark.asyncio
async def test_lightweight_engine_uses_tesseract_without_loading_multimodal_models(monkeypatch):
    from app.services import local_ocr

    called = {}

    def fake_extract(content, filename, content_type, source_language):
        called["args"] = (content, filename, content_type, source_language)
        return {"text": "native page text", "structure": {"provider": "Tesseract OCR (local)"}}

    monkeypatch.setattr(local_ocr.settings, "document_ocr_engine", "tesseract")
    monkeypatch.setattr(local_ocr, "_extract_document_sync", fake_extract)

    result = await local_ocr.LocalOCRClient().extract_document_async(
        b"pdf-bytes", "notes.pdf", "application/pdf", "en"
    )

    assert result["text"] == "native page text"
    assert called["args"] == (b"pdf-bytes", "notes.pdf", "application/pdf", "en")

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


def test_auto_script_resolution_uses_combined_packs_for_shared_scripts(monkeypatch):
    monkeypatch.setattr(
        local_ocr.pytesseract,
        "image_to_osd",
        lambda *args, **kwargs: {"script": "Devanagari"},
    )
    lang, script = local_ocr._resolve_tesseract_language(
        Image.new("RGB", (200, 200)), "auto"
    )
    assert lang == "hin+mar+san+eng"
    assert script == "Devanagari"

    monkeypatch.setattr(
        local_ocr.pytesseract,
        "image_to_osd",
        lambda *args, **kwargs: {"script": "Bengali"},
    )
    lang, script = local_ocr._resolve_tesseract_language(
        Image.new("RGB", (200, 200)), "auto"
    )
    assert lang == "ben+eng"
    assert script == "Bengali"


def test_native_pdf_table_extraction_keeps_cell_structure():
    class FakeTable:
        bbox = (10, 20, 190, 160)

        def extract(self):
            return [["Topic", "Value"], ["Latency", "42 ms"], ["Throughput", "80/s"]]

    class FakePage:
        def find_tables(self):
            return SimpleNamespace(tables=[FakeTable()])

    tables = local_ocr._native_pdf_tables(FakePage(), 3)
    assert len(tables) == 1
    assert tables[0]["page"] == 3
    assert tables[0]["rows"][1] == ["Latency", "42 ms"]
    assert tables[0]["columns"] == 2
    assert tables[0]["needs_human_review"] is True


def test_vector_graphic_regions_are_detected_without_claiming_meaning():
    class FakePage:
        rect = fitz.Rect(0, 0, 1000, 800)

        def get_images(self, full=True):
            return []

        def get_drawings(self):
            return [
                {"rect": fitz.Rect(100 + index, 100 + index, 600 + index, 500 + index)}
                for index in range(12)
            ]

    regions = local_ocr._visual_review_regions(FakePage(), 4)
    assert regions
    assert regions[-1]["detected_kind"] == "vector_graphic_or_diagram"
    assert regions[-1]["needs_human_review"] is True
    assert "No visual meaning" in regions[-1]["note"]



def test_formula_observations_keep_qwen_and_pix2text_candidates_separate():
    document = SimpleNamespace(
        ocr_structured=json.dumps({
            "formula_candidates": [{
                "page": 1,
                "region_id": "p1-formula-1",
                "detected_kind": "mathematical_formula",
                "task_kind": "math_formula_ocr",
                "ocr_text": "x^2 + 2x = 0",
                "paddle_formula_text": "x^2 + 2x = 0",
                "qwen_latex_candidate": r"\frac{a}{b}",
                "candidate_latex": r"\frac{a}{b}",
                "visual_model": "Qwen2.5-VL (local)",
                "status": "model_interpretation_unverified",
            }]
        })
    )

    observations = asyncio_run(local_ocr.get_local_visual_observations(document))

    assert len(observations) == 1
    formula = observations[0]
    assert formula["detected_kind"] == "mathematical_formula"
    assert formula["ocr_text"] == "x^2 + 2x = 0"
    assert formula["pix2text_latex_candidate"] is None
    assert formula["qwen_latex_candidate"] == r"\frac{a}{b}"
    assert formula["candidate_latex"] == r"\frac{a}{b}"
    assert formula["observation"]["kind"] == "formula"
    assert formula["observation"]["transcription"] == r"\frac{a}{b}"
    assert formula["status"] == "model_interpretation_unverified"


def test_diagram_and_chart_region_candidates_reach_learning_observations():
    document = SimpleNamespace(
        ocr_structured=json.dumps({
            "visual_regions": [{
                "page": 2,
                "region_id": "p2-chart-1",
                "detected_kind": "chart",
                "task_kind": None,
                "ocr_text": "X axis: time",
                "candidate_description": "A line chart with time on the x-axis.",
                "candidate_visible_text": ["time", "value"],
                "candidate_relationships": ["value changes over time"],
                "visual_model": "Qwen2.5-VL (local)",
                "status": "model_interpretation_unverified",
            }]
        })
    )

    observations = asyncio_run(local_ocr.get_local_visual_observations(document))

    assert len(observations) == 1
    assert observations[0]["detected_kind"] == "chart"
    assert observations[0]["observation"]["kind"] == "embedded_image_or_diagram"
    assert observations[0]["observation"]["structural_description"].startswith("A line chart")
    assert observations[0]["observation"]["labels"] == ["time", "value"]
