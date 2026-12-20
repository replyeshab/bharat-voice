from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_api_and_worker_docker_builds_limit_native_compile_parallelism():
    for dockerfile in ("Dockerfile", "worker.Dockerfile"):
        text = (BACKEND_ROOT / dockerfile).read_text(encoding="utf-8")
        assert "CMAKE_BUILD_PARALLEL_LEVEL=1" in text
        assert "MAX_JOBS=1" in text
        assert "MAKEFLAGS=-j1" in text
        assert "-DLLAMA_BUILD_TESTS=OFF" in text
        assert "-DLLAMA_BUILD_EXAMPLES=OFF" in text
        assert "-DLLAMA_BUILD_SERVER=OFF" in text


def test_api_and_worker_docker_builds_install_cpu_pytorch_before_model_extras():
    extras = '".[document-parser,local-translation,local-learning,local-vision]"'
    for dockerfile in ("Dockerfile", "worker.Dockerfile"):
        text = (BACKEND_ROOT / dockerfile).read_text(encoding="utf-8")
        cpu_wheel_step = text.index("https://download.pytorch.org/whl/cpu")
        model_extras_step = text.index(extras)
        assert cpu_wheel_step < model_extras_step
        assert "--no-cache-dir --no-compile" in text
        assert "--prefer-binary" in text


def test_api_and_worker_docker_builds_use_prebuilt_cpu_llama_wheel():
    for dockerfile in ("Dockerfile", "worker.Dockerfile"):
        text = (BACKEND_ROOT / dockerfile).read_text(encoding="utf-8")
        wheel_step = text.index("https://abetlen.github.io/llama-cpp-python/whl/cpu")
        extras_step = text.index(
            '".[document-parser,local-translation,local-learning,local-vision]"'
        )
        assert "--only-binary=llama-cpp-python" in text
        assert 'CUDA_VISIBLE_DEVICES=""' in text
        assert "-DGGML_CUDA=OFF" in text
        assert "--index-url https://download.pytorch.org/whl/cpu" in text
        assert '"llama-cpp-python>=0.3.16,<0.4"' in text
        assert wheel_step < extras_step
