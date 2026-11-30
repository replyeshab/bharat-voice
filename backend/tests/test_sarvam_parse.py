"""Regression tests for Sarvam Vision Parse output ordering and text extraction."""

from app.services.sarvam import SarvamClient


def test_parse_document_text_preserves_page_and_reading_order():
    payload = {
        "documents": [
            {
                "page_count": 2,
                "pages": [
                    {
                        "page_num": 2,
                        "blocks": [
                            {"text": "Second page, second section", "reading_order": 2},
                            {"text": "Second page, first section", "reading_order": 1},
                        ],
                    },
                    {
                        "page_num": 1,
                        "blocks": [
                            {"text": "First page, second column", "reading_order": 2},
                            {"text": "First page, first column", "reading_order": 1},
                        ],
                    },
                ],
            }
        ]
    }

    result = SarvamClient._extract_parse_result_text(payload)

    assert result == (
        "--- Page 1 ---\nFirst page, first column\n\nFirst page, second column"
        "\n\n--- Page 2 ---\nSecond page, first section\n\nSecond page, second section"
    )


def test_parse_document_text_accepts_nested_result_envelope():
    payload = {
        "result": {
            "documents": [
                {
                    "pages": [
                        {
                            "page_num": 1,
                            "blocks": [
                                {"text": "Headline", "reading_order": 1},
                                {"text": "<table><tr><td>News</td></tr></table>", "reading_order": 2},
                            ],
                        }
                    ]
                }
            ]
        }
    }

    result = SarvamClient._extract_parse_result_text(payload)

    assert result == "Headline\n\n<table><tr><td>News</td></tr></table>"
