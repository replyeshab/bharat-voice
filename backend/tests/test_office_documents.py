from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi import HTTPException

from app.services.office_documents import (
    DOCX_MIME,
    PPTX_MIME,
    OfficeDocumentError,
    extract_docx_text,
    extract_pptx_text,
    validate_office_container,
)
from app.services.file_validation import inspect_file


def _zip_bytes(files: dict[str, str]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _docx() -> bytes:
    return _zip_bytes({
        "[Content_Types].xml": "<Types/>",
        "word/document.xml": (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            "<w:p><w:r><w:t>Neural networks</w:t></w:r></w:p>"
            "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Layer</w:t></w:r></w:p></w:tc>"
            "<w:tc><w:p><w:r><w:t>Activation</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
            "<w:p><w:r><w:t>Backpropagation updates weights.</w:t></w:r></w:p>"
            "</w:body></w:document>"
        ),
    })


def _slide(text: str) -> str:
    return (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>"
        + text
        + "</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )


def _pptx() -> bytes:
    return _zip_bytes({
        "[Content_Types].xml": "<Types/>",
        "ppt/presentation.xml": (
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<p:sldIdLst><p:sldId id="2" r:id="rId2"/><p:sldId id="1" r:id="rId1"/></p:sldIdLst>'
            "</p:presentation>"
        ),
        "ppt/_rels/presentation.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="slides/slide1.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"/>'
            '<Relationship Id="rId2" Target="slides/slide2.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"/>'
            "</Relationships>"
        ),
        "ppt/slides/slide1.xml": _slide("Second in deck"),
        "ppt/slides/slide2.xml": _slide("First in deck"),
    })


def test_docx_extracts_paragraphs_and_table_text_in_document_order():
    text = extract_docx_text(_docx())

    assert text.startswith("--- Page 1 ---")
    assert text.index("Neural networks") < text.index("Layer | Activation")
    assert text.index("Layer | Activation") < text.index("Backpropagation updates")
    assert "page numbers are flow-layout dependent" in text


def test_pptx_extracts_slides_in_presentation_order():
    text = extract_pptx_text(_pptx())

    assert text.index("--- Page 1 ---") < text.index("First in deck")
    assert text.index("First in deck") < text.index("--- Page 2 ---")
    assert text.index("--- Page 2 ---") < text.index("Second in deck")


def test_file_validation_accepts_well_formed_docx_and_pptx():
    assert inspect_file("notes.docx", DOCX_MIME, _docx()) == ".docx"
    assert inspect_file("lecture.pptx", PPTX_MIME, _pptx()) == ".pptx"


def test_file_validation_rejects_a_fake_office_zip_package():
    fake = _zip_bytes({"not-an-office-file.txt": "hello"})

    with pytest.raises(HTTPException) as error:
        inspect_file("notes.docx", DOCX_MIME, fake)
    assert error.value.status_code == 415


def test_office_parser_rejects_archive_path_traversal():
    malicious = _zip_bytes({
        "[Content_Types].xml": "<Types/>",
        "word/document.xml": "<document/>",
        "../outside.txt": "not safe",
    })

    with pytest.raises(OfficeDocumentError, match="unsafe archive path"):
        validate_office_container(malicious, ".docx")


def test_office_parser_rejects_non_zip_input():
    with pytest.raises(OfficeDocumentError, match="valid ZIP"):
        extract_docx_text(b"not a zip file")
