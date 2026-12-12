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
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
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


def _omml_render(node: ET.Element) -> str:
    """Render common WordprocessingML math nodes into a readable linear candidate."""
    local = node.tag.rsplit("}", 1)[-1]
    if local == "t":
        return node.text or ""
    if local == "f":
        numerator = node.find("m:num", _NS)
        denominator = node.find("m:den", _NS)
        return f"({_omml_render(numerator) if numerator is not None else ''})/({_omml_render(denominator) if denominator is not None else ''})"
    if local in {"sSup", "sSub", "sSubSup"}:
        base = node.find("m:e", _NS)
        sub = node.find("m:sub", _NS)
        sup = node.find("m:sup", _NS)
        value = _omml_render(base) if base is not None else ""
        if sub is not None:
            value += f"_({_omml_render(sub)})"
        if sup is not None:
            value += f"^({_omml_render(sup)})"
        return value
    if local == "rad":
        degree = node.find("m:deg", _NS)
        expression = node.find("m:e", _NS)
        degree_text = _omml_render(degree) if degree is not None else ""
        body = _omml_render(expression) if expression is not None else ""
        return f"root[{degree_text}]({body})" if degree_text else f"sqrt({body})"
    if local == "nary":
        properties = node.find("m:naryPr", _NS)
        operator = "∑"
        if properties is not None:
            character = properties.find("m:chr", _NS)
            if character is not None:
                operator = character.attrib.get(f"{{{_NS['m']}}}val", operator)
        sub = node.find("m:sub", _NS)
        sup = node.find("m:sup", _NS)
        expression = node.find("m:e", _NS)
        suffix = ""
        if sub is not None:
            suffix += f"_({_omml_render(sub)})"
        if sup is not None:
            suffix += f"^({_omml_render(sup)})"
        return f"{operator}{suffix}({_omml_render(expression) if expression is not None else ''})"
    if local == "d":
        properties = node.find("m:dPr", _NS)
        begin, end = "(", ")"
        if properties is not None:
            beg = properties.find("m:begChr", _NS)
            fin = properties.find("m:endChr", _NS)
            if beg is not None:
                begin = beg.attrib.get(f"{{{_NS['m']}}}val", begin)
            if fin is not None:
                end = fin.attrib.get(f"{{{_NS['m']}}}val", end)
        body = "".join(
            _omml_render(child)
            for child in node
            if child.tag.rsplit("}", 1)[-1] != "dPr"
        )
        return begin + body + end
    return "".join(_omml_render(child) for child in node)


def _docx_paragraph_text(paragraph: ET.Element) -> str:
    parts: list[str] = []

    def visit(node: ET.Element) -> None:
        local = node.tag.rsplit("}", 1)[-1]
        if local in {"del", "delText"}:
            return
        if node.tag in {f"{{{_NS['m']}}}oMath", f"{{{_NS['m']}}}oMathPara"}:
            formula = _omml_render(node)
            if formula:
                parts.append(f" [Formula candidate: {formula}] ")
            return
        if local == "t" and node.text:
            parts.append(node.text)
            return
        if local == "tab":
            parts.append("    ")
            return
        if local == "br":
            parts.append(" ")
            return
        if local == "docPr":
            description = node.attrib.get("descr") or node.attrib.get("title")
            parts.append(
                f" [Image description: {description}]"
                if description else " [Embedded image; visual content not extracted]"
            )
            return
        for child in list(node):
            visit(child)

    visit(paragraph)
    return _clean_text("".join(parts))


def _docx_block_text(block: ET.Element) -> str:
    tag = block.tag.rsplit("}", 1)[-1]
    if tag == "p":
        return _docx_paragraph_text(block)
    if tag == "tbl":
        rows: list[str] = []
        for row in block.findall("./w:tr", _NS):
            cells: list[str] = []
            for cell in row.findall("./w:tc", _NS):
                paragraphs = [
                    _docx_paragraph_text(paragraph)
                    for paragraph in cell.findall(".//w:p", _NS)
                ]
                cell_text = " ".join(value for value in paragraphs if value).strip()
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


def _resolve_related_part(source_part: str, target: str) -> str:
    raw = target.replace("\\\\", "/")
    if raw.startswith("/"):
        parts: list[str] = []
    else:
        parts = list(PurePosixPath(source_part).parent.parts)
    for part in PurePosixPath(raw.lstrip("/")).parts:
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                raise OfficeDocumentError("Presentation relationship escapes the package root.")
            parts.pop()
        else:
            parts.append(part)
    resolved = "/".join(parts)
    if not resolved.startswith("ppt/") or ".." in PurePosixPath(resolved).parts:
        raise OfficeDocumentError("Presentation relationship resolves outside the package.")
    return resolved


def _related_slide_content(archive: ZipFile, slide_path: str) -> list[str]:
    """Extract chart values, SmartArt text and speaker notes related to one slide."""
    slide_name = PurePosixPath(slide_path).name
    rels_path = f"ppt/slides/_rels/{slide_name}.rels"
    try:
        relationships = _xml_root(archive, rels_path)
    except OfficeDocumentError:
        return []
    output: list[str] = []
    for relation in relationships.findall("rel:Relationship", _NS):
        if relation.attrib.get("TargetMode") == "External":
            continue
        relation_type = relation.attrib.get("Type", "")
        target = relation.attrib.get("Target", "")
        if not target:
            continue
        part_path = _resolve_related_part(slide_path, target)
        if not part_path.startswith("ppt/charts/") and not part_path.startswith("ppt/diagrams/") and not part_path.startswith("ppt/notesSlides/"):
            continue
        try:
            root = _xml_root(archive, part_path)
        except OfficeDocumentError:
            continue
        kind = relation_type.rsplit("/", 1)[-1].lower()
        values: list[str] = []
        if kind == "notesslide":
            # Notes placeholders of type slide-image/header/footer are not lesson text.
            for shape in root.findall(".//p:sp", _NS):
                placeholder = shape.find(".//p:ph", _NS)
                placeholder_type = placeholder.attrib.get("type", "") if placeholder is not None else ""
                if placeholder_type in {"sldImg", "sldNum", "dt", "hdr", "ftr"}:
                    continue
                words = [
                    _clean_text(node.text or "")
                    for node in shape.findall(".//a:t", _NS)
                    if _clean_text(node.text or "")
                ]
                if words:
                    values.append(" ".join(words))
        else:
            for node in root.iter():
                local = node.tag.rsplit("}", 1)[-1]
                if local in {"t", "v"} and node.text and _clean_text(node.text):
                    values.append(_clean_text(node.text))
        if values:
            label = "Speaker notes" if kind == "notesslide" else (
                "Chart data" if kind == "chart" else "SmartArt text"
            )
            output.append(f"[{label}: {' | '.join(values)}]")
    return output


def extract_pptx_text(data: bytes) -> str:
    """Extract slide text, accessible descriptions, chart/SmartArt data and notes."""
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
                properties = shape.find(".//p:cNvPr", _NS)
                if properties is not None:
                    description = properties.attrib.get("descr") or properties.attrib.get("title")
                    if description:
                        shape_texts.append(f"[Image description: {_clean_text(description)}]")
                for node in shape.findall(".//p:pic/p:nvPicPr/p:cNvPr", _NS):
                    description = node.attrib.get("descr") or node.attrib.get("title")
                    if description:
                        shape_texts.append(f"[Image description: {_clean_text(description)}]")

            # Picture alt text is often the only text accompanying a slide image.
            for picture in root.findall(".//p:pic", _NS):
                properties = picture.find(".//p:cNvPr", _NS)
                if properties is not None:
                    description = properties.attrib.get("descr") or properties.attrib.get("title")
                    if description:
                        shape_texts.append(f"[Image description: {_clean_text(description)}]")
                    else:
                        shape_texts.append("[Slide image; visual content not extracted]")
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
            shape_texts.extend(_related_slide_content(archive, slide_path))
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
