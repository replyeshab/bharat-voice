from types import MethodType

import fitz
import pytest

from app.services.sarvam_document_ai import (
    MAX_PAGES_PER_PARSE_JOB,
    SarvamDocumentAIClient,
    SarvamDocumentAIError,
)


def _pdf_bytes(page_count: int) -> bytes:
    document = fitz.open()
    for index in range(page_count):
        page = document.new_page()
        page.insert_text((72, 72), f"Document page {index + 1} has searchable learning text.")
    payload = document.tobytes()
    document.close()
    return payload


def test_document_ai_language_mapping_normalizes_locale():
    assert SarvamDocumentAIClient._language("bn") == "bn-IN"
    assert SarvamDocumentAIClient._language("en-IN") == "en-IN"
    assert SarvamDocumentAIClient._language("od") == "od-IN"


def test_document_ai_rejects_unmapped_language():
    with pytest.raises(SarvamDocumentAIError, match="language mapping"):
        SarvamDocumentAIClient._language("xyz")


def test_document_ai_pdf_batches_are_limited_to_twenty_pages():
    batches = SarvamDocumentAIClient._pdf_batches(_pdf_bytes(21))

    assert len(batches) == 2
    assert [offset for _, offset in batches] == [0, 20]
    counts = []
    for payload, _ in batches:
        part = fitz.open(stream=payload, filetype="pdf")
        counts.append(part.page_count)
        part.close()
    assert counts == [MAX_PAGES_PER_PARSE_JOB, 1]


def test_document_ai_rejects_empty_pdf():
    with pytest.raises(SarvamDocumentAIError, match="empty"):
        object.__new__(SarvamDocumentAIClient)._pdf_batches(b"")


@pytest.mark.asyncio
async def test_parse_document_preserves_page_offsets_and_reading_order():
    client = object.__new__(SarvamDocumentAIClient)
    source = _pdf_bytes(21)
    calls = []

    async def fake_parse_batch(self, content, filename, content_type, language):
        calls.append((filename, content_type, language))
        pdf = fitz.open(stream=content, filetype="pdf")
        page_count = pdf.page_count
        pdf.close()
        page_offset = 20 if "-pages-21" in filename else 0
        pages = []
        for index in range(page_count):
            pages.append({
                "page_num": index + 1,
                "image_width": 1000,
                "image_height": 1400,
                "blocks": [
                    {
                        "block_id": "later",
                        "text": f"Later block {index + 1 + page_offset}",
                        "layout_tag": "paragraph",
                        "reading_order": 2,
                        "bbox_norm": [0.1, 0.2, 0.8, 0.3],
                        "confidence": 0.94,
                    },
                    {
                        "block_id": "earlier",
                        "text": f"Earlier block {index + 1 + page_offset}",
                        "layout_tag": "paragraph",
                        "reading_order": 1,
                        "bbox_norm": [0.1, 0.1, 0.8, 0.2],
                        "confidence": 0.98,
                    },
                ],
            })
        return {"documents": [{"pages": pages, "warnings": []}]}

    client._parse_batch = MethodType(fake_parse_batch, client)

    result = await client.parse_document(
        source,
        "lecture.pdf",
        "application/pdf",
        "en",
    )

    pages = result["structure"]["pages"]
    assert len(pages) == 21
    assert pages[0]["page_num"] == 1
    assert pages[-1]["page_num"] == 21
    assert pages[-1]["blocks"][0]["text"] == "Earlier block 21"
    assert "--- Page 21 ---" in result["text"]
    assert len(calls) == 2
    assert calls[0][2] == "en-IN"


@pytest.mark.asyncio
async def test_parse_document_normalizes_raster_images_to_page_preserving_pdf():
    from io import BytesIO
    from PIL import Image

    first = Image.new("RGB", (64, 48), "white")
    second = Image.new("RGB", (64, 48), "black")
    output = BytesIO()
    first.save(output, format="TIFF", save_all=True, append_images=[second])
    first.close()
    second.close()

    client = object.__new__(SarvamDocumentAIClient)
    observed = {}

    async def fake_parse_batch(self, content, filename, content_type, language):
        observed["filename"] = filename
        observed["content_type"] = content_type
        observed["language"] = language
        pdf = fitz.open(stream=content, filetype="pdf")
        observed["page_count"] = pdf.page_count
        pages = [
            {
                "page_num": index + 1,
                "image_width": 64,
                "image_height": 48,
                "blocks": [{
                    "block_id": f"page-{index + 1}",
                    "text": f"TIFF page {index + 1}",
                    "layout_tag": "paragraph",
                    "reading_order": 1,
                    "coordinates": None,
                    "bbox_norm": [0, 0, 1, 1],
                    "confidence": 0.99,
                }],
            }
            for index in range(pdf.page_count)
        ]
        pdf.close()
        return {"documents": [{"pages": pages, "warnings": []}]}

    client._parse_batch = MethodType(fake_parse_batch, client)
    result = await client.parse_document(
        output.getvalue(),
        "scanned-notes.tiff",
        "image/tiff",
        "en",
    )

    assert observed == {
        "filename": "scanned-notes.pdf",
        "content_type": "application/pdf",
        "language": "en-IN",
        "page_count": 2,
    }
    assert [page["page_num"] for page in result["structure"]["pages"]] == [1, 2]
    assert "--- Page 2 ---" in result["text"]
