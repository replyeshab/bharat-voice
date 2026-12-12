import fitz

from app.services.sarvam_document_ai import (
    MAX_PAGES_PER_JOB,
    _candidate_tag,
    _normalise_bbox,
    _parse_pages,
    _pdf_batches,
)


def test_parse_pages_preserves_reading_order_bboxes_and_global_page_offset():
    payload = {
        "documents": [
            {
                "pages": [
                    {
                        "page_num": 1,
                        "blocks": [
                            {
                                "block_id": "p1-b2",
                                "text": "x squared",
                                "layout_tag": "Formula",
                                "reading_order": 2,
                                "bbox_norm": [0.1, 0.2, 0.6, 0.4],
                                "confidence": 0.91,
                            },
                            {
                                "block_id": "p1-b1",
                                "text": "Derivation",
                                "layout_tag": "section-title",
                                "reading_order": 1,
                                "bbox_norm": [0.1, 0.05, 0.8, 0.15],
                            },
                        ],
                    }
                ]
            }
        ]
    }

    pages = _parse_pages(payload, page_offset=20)

    assert len(pages) == 1
    assert pages[0].page_number == 21
    assert [block.block_id for block in pages[0].blocks] == ["p1-b1", "p1-b2"]
    assert pages[0].blocks[1].bbox_norm == [0.1, 0.2, 0.6, 0.4]
    assert pages[0].blocks[1].confidence == 0.91


def test_bbox_normalization_rejects_invalid_boxes():
    assert _normalise_bbox({"bbox_norm": [0.1, 0.2, 0.3, 0.4]}) == [0.1, 0.2, 0.3, 0.4]
    assert _normalise_bbox({"bbox_norm": [0.8, 0.2, 0.3, 0.4]}) is None
    assert _normalise_bbox({"bbox_norm": [0, 0, 2, 1]}) is None


def test_visual_router_selects_only_layout_visual_classes():
    assert _candidate_tag("Formula")
    assert _candidate_tag("Image")
    assert _candidate_tag("Diagram")
    assert _candidate_tag("Chart")
    assert not _candidate_tag("Paragraph")
    assert not _candidate_tag("Section Title")
    assert not _candidate_tag("Table")


def test_pdf_parser_batches_documents_at_the_provider_limit():
    source = fitz.open()
    for _ in range(MAX_PAGES_PER_JOB + 1):
        source.new_page()
    content = source.tobytes()
    source.close()

    batches = _pdf_batches(content)

    assert [offset for offset, _ in batches] == [0, MAX_PAGES_PER_JOB]
    page_counts = []
    for _, batch in batches:
        pdf = fitz.open(stream=batch, filetype="pdf")
        page_counts.append(pdf.page_count)
        pdf.close()
    assert page_counts == [MAX_PAGES_PER_JOB, 1]
