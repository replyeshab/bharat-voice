from pathlib import PurePath
from fastapi import HTTPException, UploadFile
from app.core.config import settings

ALLOWED = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}

def inspect_file(filename: str, content_type: str | None, data: bytes) -> str:
    suffix = PurePath(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, "Only PDF, PNG, JPG and WEBP files are accepted")
    if content_type not in ALLOWED[suffix]:
        raise HTTPException(415, "File extension and declared content type do not match")
    if not data or len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "File is empty or exceeds the 15 MB upload limit")
    signatures = {
        ".pdf": data.startswith(b"%PDF-"),
        ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": data.startswith(b"\xff\xd8\xff"),
        ".jpeg": data.startswith(b"\xff\xd8\xff"),
        ".webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    }
    if not signatures[suffix]:
        raise HTTPException(415, "The file content does not match its declared format")
    return suffix
