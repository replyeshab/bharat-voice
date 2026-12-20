from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.services import local_visual_understanding


def test_visual_crop_uses_normalized_bounding_box():
    image = Image.new("RGB", (1000, 800), "white")
    crop = local_visual_understanding._crop_region(image, [0.1, 0.2, 0.5, 0.6])
    assert crop is not None
    assert crop.size == (400, 320)


def test_visual_crop_rejects_invalid_or_tiny_regions():
    image = Image.new("RGB", (100, 100), "white")
    assert local_visual_understanding._crop_region(image, [0.2, 0.2, 0.2, 0.4]) is None
    assert local_visual_understanding._crop_region(image, [0, 0, 1]) is None


@pytest.mark.asyncio
async def test_worker_requires_private_b2_visual_model_manifest(monkeypatch):
    from app.services import model_artifacts

    monkeypatch.setattr(
        local_visual_understanding,
        "settings",
        SimpleNamespace(local_vision_enabled=True, local_vision_model_path=None),
    )
    monkeypatch.setattr(model_artifacts, "is_model_artifact_configured", lambda name: False)

    async def unexpected_download(name):
        raise AssertionError("No model download should occur without a manifest entry.")

    monkeypatch.setattr(model_artifacts, "prepare_model_artifact", unexpected_download)
    with pytest.raises(local_visual_understanding.LocalVisionError, match="required local Qwen vision model is unavailable"):
        await local_visual_understanding.prepare_local_vision_model_path()


@pytest.mark.asyncio
async def test_core_visual_model_cannot_be_disabled(monkeypatch):
    monkeypatch.setattr(
        local_visual_understanding,
        "settings",
        SimpleNamespace(local_vision_enabled=False, local_vision_model_path=None),
    )
    with pytest.raises(local_visual_understanding.LocalVisionError, match="must remain true"):
        await local_visual_understanding.prepare_local_vision_model_path()



@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        ("true", True),
        ("TRUE", True),
        ("false", False),
        ("no", False),
        (1, False),
        (None, False),
    ],
)
def test_handwriting_candidate_requires_explicit_positive_detection(value, expected):
    assert local_visual_understanding._is_explicit_true(value) is expected


def test_vision_adapter_returns_no_candidates_when_no_model_is_configured():
    image = Image.new("RGB", (100, 100), "white")
    regions = [{
        "page": 1,
        "region_id": "p1-image-1",
        "bbox_norm": [0.1, 0.1, 0.9, 0.9],
        "status": "needs_visual_review",
    }]
    assert local_visual_understanding.describe_visual_regions_sync(
        image, regions, None
    ) == []


def test_formula_response_requires_valid_json_and_never_accepts_free_form_text():
    result = local_visual_understanding._normalise_model_response(
        "The answer is probably x=2.",
        "math_formula_ocr",
    )
    assert result["response_valid"] is False
    assert result["latex"] is None
    assert result["uncertainties"]


def test_formula_response_preserves_symbols_and_accepts_balanced_latex():
    result = local_visual_understanding._normalise_model_response(
        '{"latex":"\\\\frac{1}{2} + x_{i+1} = 0","confidence":0.82,"uncertainties":[]}',
        "math_formula_ocr",
    )
    assert result["latex"] == r"\frac{1}{2} + x_{i+1} = 0"
    assert result["confidence"] == pytest.approx(0.82)


def test_formula_response_with_unbalanced_groups_is_withheld():
    result = local_visual_understanding._normalise_model_response(
        '{"latex":"\\\\frac{1}{2","confidence":0.9,"uncertainties":[]}',
        "math_formula_ocr",
    )
    assert result["latex"] is None
    assert any("unbalanced curly braces" in item for item in result["uncertainties"])


def test_escaped_latex_braces_are_not_counted_as_groups():
    result = local_visual_understanding._normalise_model_response(
        r'{"latex":"\\{x\\}","confidence":0.7,"uncertainties":[]}',
        "math_formula_ocr",
    )
    assert result["latex"] == r"\{x\}"


def test_handwriting_transcription_requires_explicit_detection_and_string():
    rejected = local_visual_understanding._normalise_model_response(
        '{"transcription":"x squared","confidence":0.9}',
        "handwriting_ocr",
    )
    assert rejected["handwriting_detected"] is False
    assert rejected["transcription"] is None

    malformed = local_visual_understanding._normalise_model_response(
        '{"handwriting_detected":true,"transcription":{"guess":"x squared"}}',
        "handwriting_ocr",
    )
    assert malformed["handwriting_detected"] is True
    assert malformed["transcription"] is None
    assert malformed["confidence"] is None


def test_handwriting_response_keeps_original_script_text_only_when_flagged():
    result = local_visual_understanding._normalise_model_response(
        '{"handwriting_detected":true,"transcription":"x² − 3x + 2 = 0",'
        '"script":"Latin","language_guess":"en","confidence":0.76,"uncertainties":[]}',
        "handwriting_ocr",
    )
    assert result["transcription"] == "x² − 3x + 2 = 0"
    assert result["script"] == "Latin"
    assert result["language_guess"] == "en"


def test_diagram_response_never_falls_back_to_free_form_model_prose():
    result = local_visual_understanding._normalise_model_response(
        "The arrow probably means current flows into the resistor.",
        "diagram",
    )
    assert result["description"] is None
    assert result["relationships"] == []
    assert result["response_valid"] is False


def test_diagram_fields_are_bounded_and_non_string_items_are_removed():
    result = local_visual_understanding._normalise_model_response(
        '{"description":"A two-node circuit.","visible_labels":["Vin",4,"R1"],'
        '"relationships":["Vin -> R1",null,{"from":"R1","to":"ground"}],'
        '"uncertainties":"Arrowhead is partly obscured.","confidence":82}',
        "diagram",
    )
    assert result["description"] == "A two-node circuit."
    assert result["visible_text"] == ["Vin", "R1"]
    assert result["relationships"] == ["Vin -> R1"]
    assert result["uncertainties"] == ["Arrowhead is partly obscured."]
    assert result["confidence"] is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (r'{"latex":"$x+1$"}', "x+1"),
        (r'{"latex":"$$x+1$$"}', "x+1"),
        (r'{"latex":"\\(x+1\\)"}', "x+1"),
        (r'{"latex":"\\[x+1\\]"}', "x+1"),
    ],
)
def test_formula_response_removes_only_outer_math_delimiters(raw, expected):
    result = local_visual_understanding._normalise_model_response(raw, "math_formula_ocr")
    assert result["latex"] == expected


def test_vision_bundle_resolves_one_model_and_one_projector(tmp_path):
    model = tmp_path / "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
    projector = tmp_path / "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf"
    model.write_bytes(b"model")
    projector.write_bytes(b"projector")
    found_model, found_projector = local_visual_understanding._vision_model_files(tmp_path)
    assert found_model == model
    assert found_projector == projector


def test_qwen_formula_inference_uses_data_uri_and_normalized_fields(monkeypatch):
    class FakeModel:
        messages = None

        def create_chat_completion(self, **kwargs):
            self.messages = kwargs["messages"]
            return {
                "choices": [{
                    "message": {
                        "content": '{"latex":"x^2 + 1 = 0","confidence":0.83,"uncertainties":[]}'
                    }
                }]
            }

    fake_model = FakeModel()
    monkeypatch.setattr(
        local_visual_understanding,
        "_load_model",
        lambda model_path: (fake_model, object()),
    )
    results = local_visual_understanding._describe_sync(
        Image.new("RGB", (100, 100), "white"),
        [{
            "page": 1,
            "region_id": "p1-formula-1",
            "bbox_norm": [0.1, 0.1, 0.9, 0.9],
            "task_kind": "math_formula_ocr",
            "status": "needs_visual_review",
        }],
        Path("/unused/local/model"),
        max_candidates=1,
    )
    assert len(results) == 1
    assert results[0]["candidate_latex"] == "x^2 + 1 = 0"
    assert results[0]["candidate_confidence"] == pytest.approx(0.83)
    assert results[0]["candidate_language_guess"] is None
    assert results[0]["handwriting_detected"] is False
    assert results[0]["status"] == "model_interpretation_unverified"
    image_part = fake_model.messages[0]["content"][0]
    assert image_part["type"] == "image_url"
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")


def test_cpu_qwen_multimodal_context_never_offloads_to_gpu(monkeypatch):
    import sys
    import types
    from contextlib import nullcontext

    params = SimpleNamespace(
        use_gpu=None,
        print_timings=None,
        n_threads=None,
        flash_attn_type=None,
    )

    class FakeMtmd:
        def mtmd_context_params_default(self):
            return params

        def mtmd_init_from_file(self, *args):
            return object()

        def mtmd_support_vision(self, context):
            return True

        def mtmd_free(self, context):
            return None

    class FakeQwenHandler:
        def __init__(self, clip_model_path, verbose=True):
            self.clip_model_path = clip_model_path
            self.verbose = verbose
            self.mtmd_ctx = None
            self._mtmd_cpp = FakeMtmd()

    fake_llama_cpp = types.ModuleType("llama_cpp")
    fake_llama_cpp.__path__ = []
    fake_llama_cpp.LLAMA_FLASH_ATTN_TYPE_ENABLED = 1
    fake_llama_cpp.LLAMA_FLASH_ATTN_TYPE_DISABLED = 0
    fake_format = types.ModuleType("llama_cpp.llama_chat_format")
    fake_format.Qwen25VLChatHandler = FakeQwenHandler
    fake_format.suppress_stdout_stderr = lambda disable: nullcontext()
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_llama_cpp)
    monkeypatch.setitem(sys.modules, "llama_cpp.llama_chat_format", fake_format)

    handler_type = local_visual_understanding._cpu_qwen_chat_handler_type()
    handler = handler_type(clip_model_path="/tmp/mmproj.gguf", verbose=False)
    callbacks = []
    fake_model = SimpleNamespace(
        n_threads=2,
        context_params=SimpleNamespace(flash_attn_type=0),
        model=object(),
        _stack=SimpleNamespace(callback=callbacks.append),
    )
    handler._init_mtmd_context(fake_model)

    assert params.use_gpu is False
    assert params.n_threads == 2
    assert handler.mtmd_ctx is not None
    assert len(callbacks) == 1
