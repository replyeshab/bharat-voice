import pytest
from fastapi import HTTPException
from app.services.file_validation import inspect_file


def test_accepts_valid_png_signature():
    data = b"\x89PNG\r\n\x1a\n" + b"valid-payload"
    assert inspect_file("page.png", "image/png", data) == ".png"


def test_rejects_extension_and_mime_mismatch():
    with pytest.raises(HTTPException) as error:
        inspect_file("page.png", "application/pdf", b"%PDF-1.7 content")
    assert error.value.status_code == 415


def test_rejects_fake_pdf():
    with pytest.raises(HTTPException) as error:
        inspect_file("page.pdf", "application/pdf", b"not really a pdf")
    assert error.value.status_code == 415


def test_rejects_unsupported_extension():
    with pytest.raises(HTTPException) as error:
        inspect_file("payload.svg", "image/svg+xml", b"<svg/>")
    assert error.value.status_code == 415


def test_rejects_empty_file():
    with pytest.raises(HTTPException) as error:
        inspect_file("empty.jpg", "image/jpeg", b"")
    assert error.value.status_code in (413, 415)
