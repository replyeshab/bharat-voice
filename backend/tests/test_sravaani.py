from app.services.sravaani import (
    SraVaaniClient,
    _audio_suffix,
    _extract_transcript,
    _short_language_code,
)


def test_sravaani_maps_supported_low_resource_language_names():
    assert _short_language_code("Gondi") == "gon"
    assert _short_language_code("Garo") == "grt"
    assert _short_language_code("Kokborok") == "trp"
    assert _short_language_code("Meiteilon") == "mni"


def test_sravaani_does_not_claim_unlisted_mundari_or_khasi():
    assert _short_language_code("Mundari") == "unknown"
    assert _short_language_code("Khasi") == "unknown"


def test_sravaani_extracts_transcript_and_language_metadata():
    transcript, language = _extract_transcript({
        "transcript": "A sample speech transcript.",
        "language": "Garo",
    })
    assert transcript == "A sample speech transcript."
    assert language == "grt"


def test_sravaani_extracts_plain_transcript_without_claiming_language():
    transcript, language = _extract_transcript("A sample transcript with no language label.")
    assert transcript == "A sample transcript with no language label."
    assert language == "unknown"


def test_sravaani_uses_browser_recording_file_extension():
    assert _audio_suffix("clip.webm", "audio/webm;codecs=opus") == ".webm"
    assert _audio_suffix("clip", "audio/wav") == ".wav"


def test_sravaani_uses_official_artpark_space_by_default():
    client = SraVaaniClient()
    assert client.space_id == "ARTPARK-IISc/SraVaani-Multilingual-ASR"
