"""Safe, local text extraction for Office Open XML documents.

DOCX pages are not fixed because Word reflows content by font, layout and printer.
They are therefore represented as a single source page unless an explicit page-break
was recorded by the author. PPTX slides are extracted in presentation order and
mapped to source-page references for consistent citation handling.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import PurePosixPath
import re
from zipfile import BadZipFile, ZipFile

from xml.etree import ElementTree as ET

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

MAX_ARCHIVE_ENTRIES = 3000
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_SINGLE_PART_BYTES = 30 * 1024 * 1024
MAX_COMPRESSION_RATIO = 500

_NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


class OfficeDocumentError(ValueError):
    """Raised when an Office archive is invalid or cannot be safely parsed."""


def validate_office_container(data: bytes, suffix: str) -> None:
    """Validate OOXML ZIP structure without extracting any archive member."""
    if suffix not in {".docx", ".pptx"}:
        raise OfficeDocumentError("Unsupported Office document type.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ARCHIVE_ENTRIES:
                raise OfficeDocumentError("Office document contains an invalid number of archive entries.")
            total_size = 0
            for info in infos:
                name = info.filename.replace("\\", "/")
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or not name:
                    raise OfficeDocumentError("Office document contains an unsafe archive path.")
                if info.flag_bits & 0x1:
                    raise OfficeDocumentError("Encrypted Office documents are not supported.")
                if info.file_size > MAX_SINGLE_PART_BYTES:
                    raise OfficeDocumentError("Office document contains an oversized embedded part.")
                total_size += info.file_size
                if total_size > MAX_UNCOMPRESSED_BYTES:
                    raise OfficeDocumentError("Office document expands beyond the safe processing limit.")
                if info.file_size > 1024 * 1024:
                    compressed = max(1, info.compress_size)
                    if info.file_size / compressed > MAX_COMPRESSION_RATIO:
                        raise OfficeDocumentError("Office document has an unsafe compression ratio.")

            required = (
                {"[Content_Types].xml", "word/document.xml"}
                if suffix == ".docx"
                else {"[Content_Types].xml", "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"}
            )
            names = {info.filename for info in infos}
            if not required.issubset(names):
                raise OfficeDocumentError("Office document is missing required package parts.")
    except BadZipFile as exc:
        raise OfficeDocumentError("The Office document is not a valid ZIP package.") from exc


def _xml_root(archive: ZipFile, path: str) -> ET.Element:
    try:
        payload = archive.read(path)
        return ET.fromstring(payload)
    except (KeyError, ET.ParseError) as exc:
        raise OfficeDocumentError(f"Office document contains invalid XML: {path}") from exc


def _clean_text(value: str) -> str:
    value = value.replace("\u00a0", " ")
    return re.sub(r"[ \t]+", " ", value).strip()


def _docx_block_text(block: ET.Element) -> str:
    tag = block.tag.rsplit("}", 1)[-1]
    if tag == "p":
        parts: list[str] = []
        for node in block.iter():
            local = node.tag.rsplit("}", 1)[-1]
            if local == "t" and node.text:
                parts.append(node.text)
            elif local == "tab":
                parts.append("\t")
            elif local == "br":
                parts.append("\n")
        return _clean_text("".join(parts)).replace("\n", " ")
    if tag == "tbl":
        rows: list[str] = []
        for row in block.findall("./w:tr", _NS):
            cells: list[str] = []
            for cell in row.findall("./w:tc", _NS):
                cell_text = " ".join(
                    _clean_text("".join(t.text or "" for t in para.findall(".//w:t", _NS)))
                    for para in cell.findall(".//w:p", _NS)
                ).strip()
                cells.append(cell_text)
            if any(cells):
                rows.append(" | ".join(cells))
        return "\n".join(rows)
    return ""


def extract_docx_text(data: bytes) -> str:
    """Extract document-order paragraphs and table rows from a DOCX file."""
    validate_office_container(data, ".docx")
    with ZipFile(BytesIO(data)) as archive:
        root = _xml_root(archive, "word/document.xml")
        body = root.find(".//w:body", _NS)
        if body is None:
            raise OfficeDocumentError("The DOCX document body is empty.")
        blocks: list[str] = []
        for child in list(body):
            text = _docx_block_text(child)
            if text:
                blocks.append(text)
        if not blocks:
            raise OfficeDocumentError("No readable paragraphs or tables were found in the DOCX file.")
        return "--- Page 1 ---\n" + "\n\n".join(blocks) + (
            "\n\n[DOCX note: page numbers are flow-layout dependent and are not exact page citations.]"
        )


def _relationship_target(target: str) -> str:
    """Resolve a presentation relationship target within the ppt/ package folder."""
    raw = target.replace("\\", "/")
    if raw.startswith("/"):
        candidate = PurePosixPath(raw.lstrip("/"))
    else:
        candidate = PurePosixPath("ppt") / raw
    parts: list[str] = []
    for part in candidate.parts:
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                raise OfficeDocumentError("Presentation relationship escapes the package root.")
            parts.pop()
        else:
            parts.append(part)
    resolved = "/".join(parts)
    if not resolved.startswith("ppt/slides/") or not resolved.endswith(".xml"):
        raise OfficeDocumentError("Presentation references an unsupported slide part.")
    return resolved


def extract_pptx_text(data: bytes) -> str:
    """Extract slide text in presentation order, preserving one source page per slide."""
    validate_office_container(data, ".pptx")
    with ZipFile(BytesIO(data)) as archive:
        presentation = _xml_root(archive, "ppt/presentation.xml")
        relationships = _xml_root(archive, "ppt/_rels/presentation.xml.rels")
        target_by_id = {
            rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
            for rel in relationships.findall("rel:Relationship", _NS)
        }
        slide_list = presentation.find(".//p:sldIdLst", _NS)
        if slide_list is None:
            raise OfficeDocumentError("The PPTX presentation has no slide list.")

        pages: list[str] = []
        for slide_number, slide_id in enumerate(list(slide_list), 1):
            relationship_id = slide_id.attrib.get(f"{{{_NS['r']}}}id", "")
            target = target_by_id.get(relationship_id)
            if not target:
                raise OfficeDocumentError(f"Slide {slide_number} has no valid relationship target.")
            slide_path = _relationship_target(target)
            root = _xml_root(archive, slide_path)
            shape_texts: list[str] = []
            for shape in root.findall(".//p:sp", _NS):
                texts = [
                    _clean_text(node.text or "")
                    for node in shape.findall(".//a:t", _NS)
                    if _clean_text(node.text or "")
                ]
                if texts:
                    shape_texts.append(" ".join(texts))
            # Graphic frames include slide tables; keep each row readable.
            for graphic in root.findall(".//p:graphicFrame", _NS):
                for row in graphic.findall(".//a:tr", _NS):
                    cells = []
                    for cell in row.findall("./a:tc", _NS):
                        cell_text = " ".join(
                            _clean_text(node.text or "")
                            for node in cell.findall(".//a:t", _NS)
                            if _clean_text(node.text or "")
                        )
                        cells.append(cell_text)
                    if any(cells):
                        shape_texts.append(" | ".join(cells))
            if shape_texts:
                pages.append(f"--- Page {slide_number} ---\n" + "\n".join(shape_texts))
            else:
                pages.append(f"--- Page {slide_number} ---\n[No readable text on this slide.]")

        if not pages:
            raise OfficeDocumentError("The PPTX presentation contains no readable slides.")
        return "\n\n".join(pages)


def extract_office_document_text(filename: str, data: bytes) -> str:
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix == ".docx":
        return extract_docx_text(data)
    if suffix == ".pptx":
        return extract_pptx_text(data)
    raise OfficeDocumentError("Only DOCX and PPTX are supported by the local Office parser.")
