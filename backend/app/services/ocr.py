from io import BytesIO

from PIL import Image, ImageOps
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


def extract_text(content: bytes, content_type: str, language: str | None = None) -> str:
    trained = available_ocr_languages()
    lang_code = TESSERACT_LANG.get(language or "en", "eng")
    missing = required_ocr_packs(language) - trained
    if missing:
        raise OCRUnavailable(
            "OCR traineddata is missing: " + ", ".join(sorted(missing))
        )

    try:
        if content_type == "application/pdf":
            with fitz.open(stream=content, filetype="pdf") as doc:
                if doc.page_count > 30:
                    raise ValueError("PDF contains more than 30 pages; split it into smaller files")
                pages = []
                for page in doc:
                    render_scale = 2.0
                    if (
                        page.rect.width > 5000
                        or page.rect.height > 5000
                        or page.rect.width * page.rect.height * render_scale**2 > 40_000_000
                    ):
                        raise ValueError("PDF page dimensions are too large to process safely")
                    pix = page.get_pixmap(matrix=fitz.Matrix(render_scale, render_scale), alpha=False)
                    image = Image.open(BytesIO(pix.tobytes("png")))
                    pages.append(
                        pytesseract.image_to_string(image, lang=lang_code, config="--psm 3")
                    )
                return "\n\n".join(page.strip() for page in pages if page.strip()).strip()

        with Image.open(BytesIO(content)) as source:
            if source.width * source.height > 40_000_000:
                raise ValueError("Image dimensions are too large to process safely")
            image = ImageOps.exif_transpose(source).convert("RGB")
        return pytesseract.image_to_string(image, lang=lang_code, config="--psm 3").strip()
    except (TesseractNotFoundError, OSError) as exc:
        raise OCRUnavailable("Tesseract OCR is not available in this service") from exc
