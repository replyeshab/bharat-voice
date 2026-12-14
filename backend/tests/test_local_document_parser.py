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
