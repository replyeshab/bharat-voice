from io import BytesIO
import math
import re
import unicodedata

from PIL import Image, ImageEnhance, ImageFilter, ImageOps
import fitz
import pytesseract
from pytesseract import TesseractNotFoundError

from app.core.config import settings

pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

# Existing language packs plus script-level baselines for the five focus languages.
# These are NOT language-finetuned OCR models; review their output carefully.
TESSERACT_LANG = {
    "en": "eng",
    "hi": "hin",
    "bn": "ben",
    "as": "asm",
    "or": "ori",
    "ta": "tam",
    "te": "tel",
    # Gondi and Mundari: Devanagari script baseline only.
    "gon": "hin",
    "unr": "hin",
    # Khasi and Garo: Latin-script baseline.
    "kha": "eng",
    "grt": "eng",
    # Kokborok is encountered in Latin and Bengali scripts.
    "trp": "eng+ben",
}

SCRIPT_BASELINE_LANGUAGES = {
    "gon": "Devanagari baseline (Tesseract Hindi traineddata); Gunjala/Masaram scripts are not covered.",
    "unr": "Devanagari baseline (Tesseract Hindi traineddata); validate local orthography.",
    "kha": "Latin-script baseline (Tesseract English traineddata); not Khasi-finetuned.",
    "grt": "Latin-script baseline (Tesseract English traineddata); not Garo-finetuned.",
    "trp": "Latin + Bengali script baseline (Tesseract English and Bengali traineddata).",
}

MAX_IMAGE_PIXELS = 40_000_000
MIN_UPSCALE_WIDTH = 1800
PDF_RENDER_SCALE = 3.0


class OCRUnavailable(RuntimeError):
    pass


def available_ocr_languages() -> set[str]:
    try:
        return set(pytesseract.get_languages(config=""))
    except (TesseractNotFoundError, OSError):
        return set()


def required_ocr_packs(language: str | None) -> set[str]:
    mapping = TESSERACT_LANG.get(language or "en", "eng")
    return set(mapping.split("+"))


def _clean_text(value: str) -> str:
    """Normalize OCR/PDF text without flattening paragraph boundaries."""
    value = unicodedata.normalize("NFC", value or "")
    value = value.replace("\x00", "").replace("\u00ad", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+\n", "\n", value)
    value = re.sub(r"\n[ \t]+", "\n", value)
    value = re.sub(r"[ \t]{2,}", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _has_usable_embedded_text(value: str) -> bool:
    """Avoid rasterizing searchable PDFs when their text layer is usable."""
    words = re.findall(r"\w+", value, flags=re.UNICODE)
    characters = sum(character.isalnum() for character in value)
    return characters >= 24 and len(words) >= 4


def _prepare_image(image: Image.Image) -> Image.Image:
    """Correct orientation and improve contrast/sharpness before OCR."""
    image = ImageOps.exif_transpose(image).convert("L")

    # Small phone photos and compressed scans benefit from a modest upscale.
    if image.width < MIN_UPSCALE_WIDTH:
        scale = min(2.0, MIN_UPSCALE_WIDTH / max(1, image.width))
        scale = min(
            scale,
            math.sqrt(MAX_IMAGE_PIXELS / max(1, image.width * image.height)),
        )
        if scale > 1.0:
            dimensions = (round(image.width * scale), round(image.height * scale))
            image = image.resize(dimensions, Image.Resampling.LANCZOS)

    image = ImageOps.autocontrast(image, cutoff=1)
    image = ImageEnhance.Contrast(image).enhance(1.2)
    image = ImageEnhance.Sharpness(image).enhance(1.35)
    return image.filter(ImageFilter.UnsharpMask(radius=1.2, percent=120, threshold=3))


def _require_language_packs(language: str | None) -> str:
    lang_code = TESSERACT_LANG.get(language or "en", "eng")
    missing = required_ocr_packs(language) - available_ocr_languages()
    if missing:
        raise OCRUnavailable(
            "OCR traineddata is missing: " + ", ".join(sorted(missing))
        )
    return lang_code


def _ocr_image(image: Image.Image, language: str) -> str:
    prepared = _prepare_image(image)
    result = pytesseract.image_to_string(
        prepared,
        lang=language,
        config="--oem 1 --psm 3 -c preserve_interword_spaces=1",
    )
    return _clean_text(result)


def _ocr_pdf_page(page: fitz.Page, language: str) -> str:
    width = max(1.0, float(page.rect.width))
    height = max(1.0, float(page.rect.height))
    scale = min(PDF_RENDER_SCALE, math.sqrt(MAX_IMAGE_PIXELS / (width * height)))
    if scale <= 0:
        raise ValueError("PDF page has invalid dimensions")

    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
        raise ValueError("PDF page dimensions are too large to process safely")
    with Image.open(BytesIO(pixmap.tobytes("png"))) as page_image:
        return _ocr_image(page_image, language)


def extract_text(content: bytes, content_type: str, language: str | None = None) -> str:
    """
    Extract text from the uploaded file itself.

    Searchable PDF pages use their embedded text layer. Scanned PDF pages and
    uploaded images are preprocessed and passed through Tesseract OCR.
    """
    try:
        if content_type == "application/pdf":
            page_texts: list[str] = []
            with fitz.open(stream=content, filetype="pdf") as document:
                if document.page_count == 0:
                    raise ValueError("The PDF contains no pages.")
                if document.page_count > 30:
                    raise ValueError("PDF contains more than 30 pages; split it into smaller files.")

                ocr_language: str | None = None
                for page in document:
                    embedded = _clean_text(page.get_text("text", sort=True))
                    if _has_usable_embedded_text(embedded):
                        page_texts.append(embedded)
                        continue

                    # Only require Tesseract when a page actually needs OCR.
                    if ocr_language is None:
                        ocr_language = _require_language_packs(language)
                    page_texts.append(_ocr_pdf_page(page, ocr_language))

            if len(page_texts) == 1:
                result = page_texts[0]
            else:
                result = "\n\n".join(
                    f"--- Page {index + 1} ---\n{text}"
                    for index, text in enumerate(page_texts)
                    if text
                )
            result = _clean_text(result)
            if not result:
                raise ValueError("No readable text was found in this PDF.")
            return result

        if content_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise ValueError("Unsupported document type for text extraction.")

        language_code = _require_language_packs(language)
        with Image.open(BytesIO(content)) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions are too large to process safely.")
            image = ImageOps.exif_transpose(source).copy()

        result = _ocr_image(image, language_code)
        if not result:
            raise ValueError("No readable text was found. Try a sharper, well-lit scan.")
        return result

    except (TesseractNotFoundError, OSError) as exc:
        raise OCRUnavailable("Tesseract OCR is not available in this service.") from exc
