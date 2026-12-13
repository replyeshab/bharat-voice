from io import BytesIO

import fitz
import pytest
from PIL import Image

from app.services.image_documents import (
    ImageDocumentError,
    image_document_to_pdf,
    image_pages_as_jpegs,
)


def _image_bytes(image_format: str, *, size: tuple[int, int] = (48, 32)) -> bytes:
    image = Image.new("RGB", size, "white")
    output = BytesIO()
    image.save(output, format=image_format)
    image.close()
    return output.getvalue()


def test_normalizes_bmp_and_gif_to_single_jpeg_pages():
    bmp = image_pages_as_jpegs(_image_bytes("BMP"), "image/bmp")
    gif = image_pages_as_jpegs(_image_bytes("GIF"), "image/gif")

    assert len(bmp) == 1
    assert len(gif) == 1
    for encoded in (bmp[0], gif[0]):
        with Image.open(BytesIO(encoded)) as normalized:
            assert normalized.format == "JPEG"
            assert normalized.mode == "RGB"


def test_animated_gif_is_treated_as_one_still_image():
    first = Image.new("RGB", (32, 24), "white")
    second = Image.new("RGB", (32, 24), "black")
    output = BytesIO()
    first.save(output, format="GIF", save_all=True, append_images=[second], duration=100, loop=0)
    first.close()
    second.close()

    pages = image_pages_as_jpegs(output.getvalue(), "image/gif")

    assert len(pages) == 1


def test_multipage_tiff_preserves_each_page_when_converted_to_pdf():
    first = Image.new("RGB", (40, 30), "white")
    second = Image.new("RGB", (40, 30), "black")
    output = BytesIO()
    first.save(output, format="TIFF", save_all=True, append_images=[second])
    first.close()
    second.close()

    pdf_bytes = image_document_to_pdf(output.getvalue(), "image/tiff")
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert pdf.page_count == 2
    finally:
        pdf.close()


def test_rejects_unsupported_mime_type():
    with pytest.raises(ImageDocumentError, match="not supported"):
        image_pages_as_jpegs(_image_bytes("PNG"), "image/svg+xml")


def test_rejects_image_pages_above_pixel_limit(monkeypatch):
    from app.services import image_documents

    monkeypatch.setattr(image_documents, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ImageDocumentError, match="too large"):
        image_pages_as_jpegs(_image_bytes("PNG", size=(20, 20)), "image/png")
