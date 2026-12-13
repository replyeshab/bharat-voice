"""Safe normalization helpers for raster-image learning uploads.

Static images become one source page. Multi-page TIFF files become one page per
frame. Animated GIFs intentionally use their first frame so an animation is not
mistaken for a sequence of study-document pages.
"""
from __future__ import annotations

from io import BytesIO

import fitz
from PIL import Image, ImageOps

SUPPORTED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/bmp",
    "image/gif",
    "image/tiff",
}
MAX_IMAGE_PIXELS = 40_000_000
MAX_TIFF_PAGES = 20
JPEG_PAGE_BYTES = 6_000_000
PDF_POINTS_PER_PIXEL = 72.0 / 150.0
MAX_PDF_PAGE_POINTS = 14_000.0


class ImageDocumentError(ValueError):
    """Raised when an image cannot be safely normalized for document processing."""


def image_pages_as_jpegs(content: bytes, content_type: str) -> list[bytes]:
    """Decode supported raster formats into bounded, orientation-correct JPEG pages."""
    if not content:
        raise ImageDocumentError("The uploaded image is empty.")
    if content_type not in SUPPORTED_IMAGE_TYPES:
        raise ImageDocumentError("This image format is not supported for document processing.")

    try:
        with Image.open(BytesIO(content)) as source:
            frame_count = int(getattr(source, "n_frames", 1) or 1)
            # TIFF is a document-like format and may legitimately contain many pages.
            # GIF is an animation format; only the first still frame is treated as a page.
            page_count = frame_count if content_type == "image/tiff" else 1
            if page_count > MAX_TIFF_PAGES:
                raise ImageDocumentError(
                    f"This TIFF contains {page_count} pages. Upload at most {MAX_TIFF_PAGES} pages per file."
                )

            pages: list[bytes] = []
            for frame_index in range(page_count):
                source.seek(frame_index)
                if source.width <= 0 or source.height <= 0:
                    raise ImageDocumentError("The image contains an invalid page size.")
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ImageDocumentError(
                        "The image page is too large to process safely. Resize it or upload a crop."
                    )
                source.load()
                frame = ImageOps.exif_transpose(source.copy())
                if frame.mode in {"RGBA", "LA"} or "transparency" in frame.info:
                    rgba = frame.convert("RGBA")
                    background = Image.new("RGBA", rgba.size, "white")
                    frame = Image.alpha_composite(background, rgba).convert("RGB")
                else:
                    frame = frame.convert("RGB")

                quality_steps = (95, 93, 91, 89, 87, 85)
                encoded: bytes | None = None
                while encoded is None:
                    for quality in quality_steps:
                        output = BytesIO()
                        frame.save(
                            output,
                            format="JPEG",
                            quality=quality,
                            optimize=True,
                            progressive=True,
                        )
                        candidate = output.getvalue()
                        if len(candidate) <= JPEG_PAGE_BYTES:
                            encoded = candidate
                            break
                    if encoded is not None:
                        break
                    width, height = frame.size
                    if min(width, height) <= 900:
                        raise ImageDocumentError(
                            "This image page is too large for a safe OCR request. Crop or resize it."
                        )
                    frame = frame.resize(
                        (max(1, round(width * 0.86)), max(1, round(height * 0.86))),
                        Image.Resampling.LANCZOS,
                    )
                pages.append(encoded)
            if not pages:
                raise ImageDocumentError("The image contains no readable pages.")
            return pages
    except ImageDocumentError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageDocumentError("The uploaded image could not be decoded safely.") from exc


def image_document_to_pdf(content: bytes, content_type: str) -> bytes:
    """Represent normalized raster pages as a PDF for layout-aware page processing."""
    jpeg_pages = image_pages_as_jpegs(content, content_type)
    pdf = fitz.open()
    try:
        for jpeg in jpeg_pages:
            with Image.open(BytesIO(jpeg)) as image:
                width, height = image.size
            scale = min(
                PDF_POINTS_PER_PIXEL,
                MAX_PDF_PAGE_POINTS / max(width, height, 1),
            )
            page = pdf.new_page(
                width=max(1.0, width * scale),
                height=max(1.0, height * scale),
            )
            page.insert_image(page.rect, stream=jpeg)
        return pdf.tobytes(garbage=3, deflate=True)
    finally:
        pdf.close()
