import pytest

from app.services.sarvam_dubbing import normalize_dubbing_language


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", "en-IN"),
        ("bn", "bn-IN"),
        ("as_IN", "as-IN"),
        ("or-IN", "or-IN"),
        ("ta", "ta-IN"),
    ],
)
def test_normalize_supported_dubbing_language(language, expected):
    assert normalize_dubbing_language(language) == expected


def test_auto_detection_is_only_allowed_for_source_language():
    assert normalize_dubbing_language("auto", allow_auto=True) == "auto"
    with pytest.raises(ValueError):
        normalize_dubbing_language("auto")


@pytest.mark.parametrize("language", ["fr", "de", "xyz"])
def test_unsupported_dubbing_language_is_rejected(language):
    with pytest.raises(ValueError, match="Video dubbing currently supports"):
        normalize_dubbing_language(language)
