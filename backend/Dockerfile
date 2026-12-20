FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    CUDA_VISIBLE_DEVICES="" DOCUMENT_PARSER_DEVICE=cpu MATH_OCR_DEVICE=cpu \
    CMAKE_BUILD_PARALLEL_LEVEL=1 MAX_JOBS=1 MAKEFLAGS=-j1 \
    CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_METAL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF"
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 libgl1 build-essential cmake git tesseract-ocr tesseract-ocr-osd tesseract-ocr-eng tesseract-ocr-ben tesseract-ocr-hin tesseract-ocr-guj tesseract-ocr-kan tesseract-ocr-mal tesseract-ocr-mar tesseract-ocr-ori tesseract-ocr-pan tesseract-ocr-tam tesseract-ocr-tel tesseract-ocr-urd tesseract-ocr-san && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
# Every runtime image contains the complete offline document-intelligence backbone.
# These dependencies are intentionally unconditional: the worker must not start in a
# reduced OCR-only or paid-provider-fallback configuration.
# Install CPU-only PyTorch and llama.cpp wheels before resolving model extras. This avoids
# CUDA runtime packages and avoids compiling llama.cpp from source in a constrained builder.
RUN python -m pip install --upgrade pip setuptools wheel && \
    python -m pip install --no-cache-dir --no-compile \
      --index-url https://download.pytorch.org/whl/cpu \
      "torch>=2.4,<3.0" && \
    python -m pip install --no-cache-dir --no-compile --only-binary=llama-cpp-python \
      --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu \
      "llama-cpp-python>=0.3.16,<0.4" && \
    python -m pip install --no-cache-dir --no-compile --prefer-binary \
      ".[document-parser,local-translation,local-learning,local-vision]"
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh
EXPOSE 8000
# Migrate once, then keep the API and ARQ worker alive in the same web container.
CMD ["./entrypoint.sh"]
