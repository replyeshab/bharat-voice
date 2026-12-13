from io import BytesIO
from types import SimpleNamespace

import fitz
import pytest
from PIL import Image

from app.services import visual_understanding as visual


def _image_bytes(size=(320, 240)) -> bytes:
    image = Image.new("RGB", size, "white")
    output = BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


def test_candidate_kind_routes_formula_figure_table_handwriting_and_math_text():
    assert visual._candidate_kind({"layout_tag": "Formula"}) == "formula"
    assert visual._candidate_kind({"layout_tag": "Diagram"}) == "figure"
    assert visual._candidate_kind({"layout_tag": "Table"}) == "table"
    assert visual._candidate_kind({"layout_tag": "handwritten_text"}) == "handwriting"
    assert visual._candidate_kind({"text": "cursive notes", "confidence": 0.31}) == "handwriting"
    assert visual._candidate_kind({"text": "unclear sentence", "confidence": 0.58}) == "low_confidence_region"
    assert visual._candidate_kind({"text": r"\frac{a}{b} = c"}) == "formula"
    assert visual._candidate_kind({"text": "An ordinary prose sentence."}) is None

def test_box_overlap_handles_partial_and_disjoint_regions():
    assert visual._boxes_overlap([0, 0, 10, 10], [0, 0, 10, 10]) == 1
    assert visual._boxes_overlap([0, 0, 10, 10], [20, 20, 30, 30]) == 0
    assert 0 < visual._boxes_overlap([0, 0, 10, 10], [5, 5, 15, 15]) < 1


def test_region_crop_respects_normalized_bounds():
    pdf = fitz.open()
    page = pdf.new_page(width=600, height=800)
    page.draw_rect(fitz.Rect(100, 200, 300, 350), color=(0, 0, 0))
    metadata = {"image_width": 600, "image_height": 800}
    block = {"bbox_norm": [100 / 600, 200 / 800, 300 / 600, 350 / 800]}

    crop = visual._region_crop(pdf, 0, metadata, block)
    pdf.close()

    assert crop is not None
    with Image.open(BytesIO(crop)) as image:
        assert image.format == "JPEG"
        assert image.width > 100
        assert image.height > 60


def test_pix2text_page_layout_extracts_formula_regions(monkeypatch):
    class FakeElement:
        type = SimpleNamespace(name="FORMULA")
        box = [20, 30, 180, 90]
        meta = {"text": r"\frac{a}{b}"}
        text = r"\frac{a}{b}"
        score = 0.91

    class FakeEngine:
        def recognize_page(self, image, **kwargs):
            assert kwargs["text_contain_formula"] is True
            return SimpleNamespace(elements=[FakeElement()])

    monkeypatch.setattr(visual, "_load_pix2text_engine", lambda: FakeEngine())

    regions = visual._recognize_page_with_pix2text(_image_bytes(), page_number=3)

    assert len(regions) == 1
    assert regions[0]["layout_tag"] == "Formula"
    assert regions[0]["pix2text_latex_candidate"] == r"\frac{a}{b}"
    assert regions[0]["detection_source"].startswith("Pix2Text")


@pytest.mark.asyncio
async def test_embedded_pdf_images_are_routed_to_visual_model(monkeypatch):
    from app.core.config import settings

    class FakeSarvamClient:
        async def image_chat_completion(self, image, prompt, **kwargs):
            assert image.startswith(b"\xff\xd8")
            assert "visible labels" in prompt
            return (
                '{"kind":"figure","transcription":"","latex_candidate":null,'
                '"structural_description":"A labelled block diagram.",'
                '"labels":["Input","Output"],"relationships":["Input connects to Output"],'
                '"uncertainties":[],"needs_human_review":true}'
            )

    monkeypatch.setattr(settings, "sarvam_api_key", "test-sarvam-key")
    monkeypatch.setattr(settings, "math_ocr_enabled", False)
    monkeypatch.setattr(visual, "SarvamClient", FakeSarvamClient)

    pdf = fitz.open()
    page = pdf.new_page(width=600, height=800)
    page.insert_image(fitz.Rect(100, 120, 400, 420), stream=_image_bytes())
    content = pdf.tobytes()
    pdf.close()

    result = await visual.analyze_document_visual_regions(
        content,
        "application/pdf",
        {
            "pages": [
                {
                    "page_num": 1,
                    "image_width": 600,
                    "image_height": 800,
                    "blocks": [
                        {
                            "block_id": "p1-heading",
                            "layout_tag": "section-header",
                            "text": "System architecture",
                            "reading_order": 1,
                        }
                    ],
                }
            ]
        },
    )

    observed = [item for item in result if item.get("status") == "model_interpretation_unverified"]
    assert observed
    assert observed[0]["detected_kind"] == "figure"
    assert observed[0]["detection_source"] == "PyMuPDF embedded image geometry"
    assert observed[0]["needs_human_review"] is True
    assert observed[0]["observation"]["structural_description"] == "A labelled block diagram."
    status = next(item for item in result if item.get("status") == "layout_analysis_status")
    assert status["regions_sent_to_vision"] >= 1
