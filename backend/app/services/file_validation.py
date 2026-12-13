from pathlib import PurePath

from fastapi import HTTPException

from app.core.config import settings
from app.services.office_documents import (
    DOCX_MIME,
    PPTX_MIME,
    OfficeDocumentError,
    validate_office_container,
)

ALLOWED = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
    ".bmp": {"image/bmp"},
    ".gif": {"image/gif"},
    ".tif": {"image/tiff"},
    ".tiff": {"image/tiff"},
    ".docx": {DOCX_MIME},
    ".pptx": {PPTX_MIME},
}


def inspect_file(filename: str, content_type: str | None, data: bytes) -> str:
    """Validate extension, declared MIME, size and file/container signature."""
    suffix = PurePath(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, "Only PDF, PNG, JPG, WEBP, BMP, GIF, TIFF, DOCX and PPTX files are accepted")
    if content_type not in ALLOWED[suffix]:
        raise HTTPException(415, "File extension and declared content type do not match")
    if not data or len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "File is empty or exceeds the 15 MB upload limit")

    if suffix in {".docx", ".pptx"}:
        if not data.startswith(b"PK\x03\x04"):
            raise HTTPException(415, "The Office file does not contain a valid ZIP signature")
        try:
            validate_office_container(data, suffix)
        except OfficeDocumentError as exc:
            raise HTTPException(415, str(exc)) from exc
        return suffix

    signatures = {
        ".pdf": data.startswith(b"%PDF-"),
        ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": data.startswith(b"\xff\xd8\xff"),
        ".jpeg": data.startswith(b"\xff\xd8\xff"),
        ".webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        ".bmp": data.startswith(b"BM"),
        ".gif": data.startswith((b"GIF87a", b"GIF89a")),
        ".tif": data.startswith((b"II*\\x00", b"MM\\x00*")),
        ".tiff": data.startswith((b"II*\\x00", b"MM\\x00*")),
    }
    if not signatures[suffix]:
        raise HTTPException(415, "The file content does not match its declared format")
    return suffix
