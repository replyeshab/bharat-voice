from app.services.local_document_parser import _as_text, _normalise_block, _result_payload


def test_normalise_block_supports_axis_aligned_boxes():
    block = _normalise_block(
        {
            "block_id": 4,
            "block_order": 2,
            "block_label": "text",
            "block_content": "Page body",
            "block_bbox": [10, 20, 90, 60],
            "confidence": 0.91,
        },
        index=0,
        image_width=100,
        image_height=100,
        page_number=1,
    )
    assert block is not None
    assert block["coordinates"] == {"x1": 10.0, "y1": 20.0, "x2": 90.0, "y2": 60.0}
    assert block["reading_order"] == 2
    assert block["bbox_norm"] == [0.1, 0.2, 0.9, 0.6]


def test_normalise_block_supports_pp_doclayout_quadrilaterals():
    block = _normalise_block(
        {
            "block_id": 5,
            "block_order": 1,
            "block_label": "figure",
            "block_content": "",
            "block_bbox": [[10, 20], [90, 15], [95, 65], [5, 70]],
        },
        index=0,
        image_width=100,
        image_height=100,
        page_number=3,
    )
    assert block is not None
    assert block["coordinates"] == {"x1": 5.0, "y1": 15.0, "x2": 95.0, "y2": 70.0}
    assert block["page"] == 3
    assert block["layout_tag"] == "figure"


def test_normalise_block_rejects_invalid_geometry():
    assert _normalise_block(
        {"block_bbox": [1, 2, 1, 2]},
        index=0,
        image_width=100,
        image_height=100,
        page_number=1,
    ) is None


def test_as_text_handles_paddle_markdown_payload_shapes():
    assert _as_text({"markdown_texts": ["First line", {"text": "Second line"}]}) == "First line\nSecond line"


def test_result_payload_accepts_nested_paddle_json():
    result = type("Result", (), {"json": {"res": {"parsing_res_list": []}}})()
    assert _result_payload(result) == {"parsing_res_list": []}



def _make_scan_pdf():
    import fitz

    document = fitz.open()
    document.new_page(width=612, height=792)
    content = document.tobytes()
    document.close()
    return content


def test_math_and_visual_regions_are_classified_from_layout_and_ocr_text():
    from app.services.local_document_parser import _is_formula_region, _is_visual_region

    assert _is_formula_region("formula", "")
    assert _is_formula_region("text", r"\frac{a}{b} = x^2")
    assert _is_formula_region("text", "dy/dx = 2x")
    assert not _is_formula_region("text", "This is an ordinary paragraph.")
    assert _is_visual_region("chart")
    assert _is_visual_region("flowchart")
    assert _is_visual_region("schematic")
    assert not _is_visual_region("body_text")


def test_scanned_page_routes_formula_and_diagram_regions_through_qwen(monkeypatch, tmp_path):
    from pathlib import Path

    from app.services import local_document_parser

    calls = []

    class FakeResult:
        json = {
            "res": {
                "parsing_res_list": [
                    {
                        "block_id": 1,
                        "block_order": 1,
                        "block_label": "formula",
                        "block_content": r"x^2 + 2x = 0",
                        "block_bbox": [100, 100, 700, 260],
                        "confidence": 0.97,
                    },
                    {
                        "block_id": 2,
                        "block_order": 2,
                        "block_label": "chart",
                        "block_content": "OCR labels: Input, Output",
                        "block_bbox": [100, 400, 900, 1100],
                        "confidence": 0.94,
                    },
                    {
                        "block_id": 3,
                        "block_order": 3,
                        "block_label": "text",
                        "block_content": "The result follows from the equation.",
                        "block_bbox": [100, 1200, 1200, 1500],
                        "confidence": 0.50,
                    },
                ]
            }
        }
        markdown = {"markdown_texts": ["x^2 + 2x = 0\nThe result follows from the equation."]}

    class FakePipeline:
        def predict(self, input_path, **kwargs):
            assert Path(input_path).is_file()
            assert kwargs["use_ocr_for_image_block"] is True
            assert kwargs["format_block_content"] is True
            return [FakeResult()]

    def fake_vision(image, regions, model_path, **kwargs):
        calls.extend(regions)
        output = []
        for region in regions:
            if region.get("task_kind") == "math_formula_ocr":
                output.append({
                    "region_id": region["region_id"],
                    "candidate_latex": r"\frac{a}{b} = x^2",
                    "candidate_transcription": r"\frac{a}{b} = x^2",
                    "visual_model": "Qwen2.5-VL (local)",
                    "status": "model_interpretation_unverified",
                })
            elif region.get("task_kind") == "handwriting_ocr":
                output.append({
                    "region_id": region["region_id"],
                    "candidate_transcription": "Handwritten derivation candidate",
                    "handwriting_detected": True,
                    "candidate_confidence": 0.82,
                    "visual_model": "Qwen2.5-VL (local)",
                    "status": "model_interpretation_unverified",
                })
            else:
                output.append({
                    "region_id": region["region_id"],
                    "candidate_description": "A chart with visible Input and Output labels.",
                    "candidate_visible_text": ["Input", "Output"],
                    "candidate_relationships": ["Input points to Output"],
                    "visual_model": "Qwen2.5-VL (local)",
                    "status": "model_interpretation_unverified",
                })
        return output

    monkeypatch.setattr(local_document_parser, "_load_pipeline", lambda root: FakePipeline())
    monkeypatch.setattr(local_document_parser, "describe_visual_regions_sync", fake_vision)

    parsed = local_document_parser._extract_sync(
        _make_scan_pdf(),
        "math-and-diagram-scan.pdf",
        "application/pdf",
        "en",
        tmp_path,
        tmp_path,
    )

    formula = parsed["structure"]["formula_candidates"][0]
    diagram = next(
        item for item in parsed["structure"]["visual_regions"]
        if item.get("detected_kind") == "chart"
    )
    assert any(item.get("task_kind") == "math_formula_ocr" for item in calls)
    assert any(item.get("detected_kind") == "chart" for item in calls)
    assert any(
        item.get("task_kind") == "handwriting_ocr"
        and item.get("region_id") == "p1-handwriting-page-audit"
        for item in calls
    )
    page_handwriting = next(
        item for item in parsed["structure"]["visual_regions"]
        if item.get("detected_kind") == "handwriting_page_audit"
    )
    assert page_handwriting["candidate_transcription"] == "Handwritten derivation candidate"
    assert formula["ocr_text"] == "x^2 + 2x = 0"
    assert formula["qwen_latex_candidate"] == r"\frac{a}{b} = x^2"
    assert formula["status"] == "model_interpretation_unverified"
    assert diagram["candidate_description"].startswith("A chart")
    assert "The result follows" in parsed["text"]
    # The chart's block text must survive even when page Markdown contains other text.
    assert "OCR labels: Input, Output" in parsed["text"]
    assert "[Structured OCR region: chart;" in parsed["text"]



def test_pipeline_defaults_enable_image_block_ocr_and_markdown_formatting(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace

    from app.services import local_document_parser

    captured = {}

    def fake_paddle_ocr_vl(**kwargs):
        captured.update(kwargs)
        return object()

    fake_module = SimpleNamespace(PaddleOCRVL=fake_paddle_ocr_vl)
    monkeypatch.setitem(sys.modules, "paddleocr", fake_module)
    monkeypatch.setattr(local_document_parser, "_PIPELINE", None)
    monkeypatch.setattr(local_document_parser, "_PIPELINE_ROOT", None)

    local_document_parser._load_pipeline(tmp_path)

    assert captured["use_ocr_for_image_block"] is True
    assert captured["format_block_content"] is True
    assert captured["use_chart_recognition"] is True
    assert captured["use_layout_detection"] is True


def test_stem_region_router_catches_matrices_and_braced_indices():
    from app.services.local_document_parser import _is_formula_region

    assert _is_formula_region("matrix", "")
    assert _is_formula_region("display_formula", "")
    assert _is_formula_region("text", r"A_{i+1,j} = B_{ij}")
    assert _is_formula_region("text", r"\begin{bmatrix}1 & 0\\0 & 1\end{bmatrix}")


def test_stem_region_router_catches_circuit_and_structural_diagrams():
    from app.services.local_document_parser import _is_visual_region

    assert _is_visual_region("circuit_diagram")
    assert _is_visual_region("block_diagram")
    assert _is_visual_region("network_diagram")
    assert _is_visual_region("state_machine")
    assert _is_visual_region("logic_gate_diagram")
