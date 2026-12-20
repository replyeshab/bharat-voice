import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize("field", ["document_parser_device", "math_ocr_device"])
def test_document_and_math_models_reject_gpu_device_settings(field: str) -> None:
    with pytest.raises(ValidationError, match="CPU-only"):
        Settings(_env_file=None, **{field: "cuda"})


def test_document_and_math_devices_normalize_to_cpu() -> None:
    settings = Settings(
        _env_file=None,
        document_parser_device="CPU",
        math_ocr_device="cpu",
    )
    assert settings.document_parser_device == "cpu"
    assert settings.math_ocr_device == "cpu"
    assert settings.local_vision_min_ram_gb == 16.0
