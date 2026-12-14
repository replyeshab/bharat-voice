import io
import wave

import pytest
from PIL import Image

from app.services.bodhan import (
    BODHAN_OCR_LANGUAGES,
    BODHAN_TTS_LANGUAGES,
    BodhanClient,
    BodhanProviderError,
    _clean_text,
    _merge_wav_chunks,
    _short_language,
    _split_speech_text,
)


def _sample_wav(frames: int = 240) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\x00\x00" * frames)
    return output.getvalue()


def test_bodhan_language_coverage_includes_indic_preview_languages():
    assert {"mni", "brx", "sat", "as", "bn"} <= BODHAN_TTS_LANGUAGES
    assert {"mni", "brx", "sat"} <= BODHAN_OCR_LANGUAGES
    assert {"gon", "grt", "trp", "unr", "kha"}.isdisjoint(BODHAN_TTS_LANGUAGES)
    assert {"gon", "grt", "trp", "unr", "kha"}.isdisjoint(BODHAN_OCR_LANGUAGES)


def test_bodhan_normalizes_language_aliases():
    assert _short_language("mni-IN") == "mni"
    assert _short_language("od-IN") == "or"
    assert _short_language("sat") == "sat"


def test_bodhan_cleans_markdown_output_without_destroying_script():
    assert _clean_text("  ꯃꯤꯇꯩ\u00ad\n\n\nভাষা  ") == "ꯃꯤꯇꯩ\n\nভাষা"


def test_bodhan_splits_long_speech_text_into_small_chunks():
    text = ("A short sentence. " * 80).strip()
    chunks = _split_speech_text(text)
    assert len(chunks) > 1
    assert all(len(chunk) <= 360 for chunk in chunks)
    assert "".join(chunks).replace(" ", "") == text.replace(" ", "")


def test_bodhan_merges_wav_chunks():
    merged = _merge_wav_chunks([_sample_wav(), _sample_wav(frames=120)])
    with wave.open(io.BytesIO(merged), "rb") as wav:
        assert wav.getframerate() == 24000
        assert wav.getnchannels() == 1
        assert wav.getnframes() == 360


@pytest.mark.asyncio
async def test_bodhan_ocr_processes_pdf_one_page_at_a_time(monkeypatch):
    import fitz

    pdf = fitz.open()
    pdf.new_page()
    pdf.new_page()
    data = pdf.tobytes()
    pdf.close()

    client = object.__new__(BodhanClient)
    seen = []

    async def fake_page(self, image):
        seen.append(image)
        return f"Page {len(seen)} extracted text"

    monkeypatch.setattr(client, "_post_ocr_page", fake_page.__get__(client, BodhanClient))
    result = await client.extract_document_text(data, "application/pdf")

    assert len(seen) == 2
    assert "Page 1 extracted text" in result
    assert "Page 2 extracted text" in result


@pytest.mark.asyncio
async def test_bodhan_tts_uses_requested_language_and_merges_audio(monkeypatch):
    client = object.__new__(BodhanClient)
    requested = []

    async def fake_chunk(self, text, language):
        requested.append(language)
        return _sample_wav()

    monkeypatch.setattr(client, "_post_speech_chunk", fake_chunk.__get__(client, BodhanClient))
    result = await client.text_to_speech("ꯃꯤꯇꯩꯂꯣꯟ", "mni-IN")

    assert requested == ["mni"]
    with wave.open(io.BytesIO(result), "rb") as wav:
        assert wav.getnframes() == 240


@pytest.mark.asyncio
async def test_bodhan_tts_rejects_language_outside_model_coverage():
    client = object.__new__(BodhanClient)
    with pytest.raises(BodhanProviderError, match="does not list"):
        await client.text_to_speech("Gondi example", "gon")


@pytest.mark.asyncio
async def test_bodhan_pdf_reuses_searchable_text_without_api_call(monkeypatch):
    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "This searchable newspaper page already has enough embedded text.")
    data = pdf.tobytes()
    pdf.close()

    client = object.__new__(BodhanClient)

    async def unexpected_ocr(self, image_bytes):
        raise AssertionError("Bodhan OCR should not be charged for a searchable text layer.")

    monkeypatch.setattr(client, "_post_ocr_page", unexpected_ocr.__get__(client, BodhanClient))
    result = await client.extract_document_text(data, "application/pdf")

    assert "searchable newspaper page" in result


def test_bodhan_preview_tts_languages_are_marked_separately():
    from app.services.bodhan import BODHAN_TTS_PREVIEW_LANGUAGES, BODHAN_TTS_PRODUCTION_LANGUAGES

    assert {"mni", "brx", "sat"} <= BODHAN_TTS_PREVIEW_LANGUAGES
    assert {"en", "hi", "bn"} <= BODHAN_TTS_PRODUCTION_LANGUAGES


@pytest.mark.asyncio
async def test_language_registry_exposes_local_ocr_and_separate_tts_coverage(monkeypatch):
    from types import SimpleNamespace
    from app.api import languages

    monkeypatch.setattr(
        languages,
        "settings",
        SimpleNamespace(
            sravaani_space_id="ARTPARK-IISc/SraVaani-Multilingual-ASR",
            sarvam_ready=False,
            bodhan_api_key="test-bodhan-key",
        ),
    )
    result = await languages.list_languages()
    entries = {item["code"]: item for item in result["languages"]}

    for code in ("en", "hi", "bn", "mni", "brx", "sat"):
        ocr = entries[code]["capabilities"]["ocr"]
        assert "paddleocr_vl_1_8" in ocr["providers"]
        assert "bodhan_indic_ocr" not in ocr["providers"]

    assert entries["en"]["capabilities"]["ocr"]["status"] == "model_required"
    assert entries["mni"]["capabilities"]["ocr"]["status"] == "model_required"
    for code in ("gon", "grt", "trp"):
        assert not entries[code]["capabilities"]["ocr"]["providers"]["paddleocr_vl_1_8"]["supported"]
        assert entries[code]["capabilities"]["ocr"]["quality"] == "research"
        assert entries[code]["capabilities"]["speech_recognition"]["providers"]["sravaani"]["supported"]
        assert entries[code]["capabilities"]["speech_recognition"]["status"] == "available"

    for code in ("mni", "brx", "sat"):
        tts = entries[code]["capabilities"]["text_to_speech"]["providers"]["bodhan_indic_speak"]
        assert tts["configured"]
    assert entries["mni"]["capabilities"]["text_to_speech"]["providers"]["bodhan_indic_speak"]["quality"] == "preview"

def test_bodhan_uses_speaker_recorded_in_each_language():
    from app.services.bodhan import BODHAN_LANGUAGE_VOICES

    assert BODHAN_LANGUAGE_VOICES["mni"] == "Thoibi"
    assert BODHAN_LANGUAGE_VOICES["brx"] == "Gwrbw"
    assert BODHAN_LANGUAGE_VOICES["sat"] == "Phulmani"
    assert BODHAN_LANGUAGE_VOICES["en"] == "Amit"


def _sample_png() -> bytes:
    image = Image.new("RGB", (480, 180), "white")
    output = io.BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


@pytest.mark.asyncio
async def test_bodhan_ocr_retries_empty_page_with_enhanced_scan(monkeypatch):
    client = object.__new__(BodhanClient)
    attempts = []

    async def fake_page(self, image_bytes):
        attempts.append(image_bytes)
        if len(attempts) == 1:
            raise BodhanProviderError("Bodhan OCR returned an empty page.")
        return "Recovered Indic newspaper headline and body text."

    monkeypatch.setattr(client, "_post_ocr_page", fake_page.__get__(client, BodhanClient))
    monkeypatch.setattr(
        BodhanClient,
        "_enhance_scan_image",
        staticmethod(lambda _image: b"enhanced-scan-image"),
    )

    result = await client.extract_document_text(_sample_png(), "image/png")

    assert result == "Recovered Indic newspaper headline and body text."
    assert attempts[0] != attempts[1]
    assert len(attempts) == 2


@pytest.mark.asyncio
async def test_bodhan_ocr_does_not_retry_quota_or_provider_errors(monkeypatch):
    client = object.__new__(BodhanClient)
    calls = {"count": 0}

    async def fail_quota(self, _image_bytes):
        calls["count"] += 1
        raise BodhanProviderError("Bodhan credit or quota limit was reached.")

    monkeypatch.setattr(client, "_post_ocr_page", fail_quota.__get__(client, BodhanClient))

    with pytest.raises(BodhanProviderError, match="quota"):
        await client.extract_document_text(_sample_png(), "image/png")

    assert calls["count"] == 1


@pytest.mark.asyncio
async def test_bodhan_ocr_preserves_multipage_tiff_boundaries(monkeypatch):
    image = Image.new("RGB", (64, 48), "white")
    second = Image.new("RGB", (64, 48), "black")
    output = io.BytesIO()
    image.save(output, format="TIFF", save_all=True, append_images=[second])
    image.close()
    second.close()

    client = object.__new__(BodhanClient)
    observed = []

    async def fake_page(self, image_bytes):
        observed.append(image_bytes)
        return f"Recognized TIFF page {len(observed)}"

    monkeypatch.setattr(client, "_post_ocr_page", fake_page.__get__(client, BodhanClient))
    result = await client.extract_document_text(output.getvalue(), "image/tiff")

    assert len(observed) == 2
    assert "--- Page 1 ---" in result
    assert "Recognized TIFF page 1" in result
    assert "--- Page 2 ---" in result
    assert "Recognized TIFF page 2" in result
