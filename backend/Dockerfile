FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 CMAKE_BUILD_PARALLEL_LEVEL=1 MAX_JOBS=1 MAKEFLAGS=-j1 CMAKE_ARGS="-DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF" \
    OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
# Lightweight default for low-RAM CPU hosts. Heavy local models are opt-in.
ARG INSTALL_HEAVY_MODELS=false
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-osd tesseract-ocr-eng tesseract-ocr-ben \
    tesseract-ocr-hin tesseract-ocr-guj tesseract-ocr-kan tesseract-ocr-mal \
    tesseract-ocr-mar tesseract-ocr-ori tesseract-ocr-pan tesseract-ocr-tam \
    tesseract-ocr-tel tesseract-ocr-urd tesseract-ocr-san \
    libglib2.0-0 libgomp1 libgl1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
RUN python -m pip install --upgrade pip setuptools wheel && \
    python -m pip install --no-cache-dir --no-compile . && \
    if [ "$INSTALL_HEAVY_MODELS" = "true" ]; then \
      python -m pip install --no-cache-dir --no-compile \
        --extra-index-url https://download.pytorch.org/whl/cpu "torch>=2.4,<3.0" && \
      python -m pip install --no-cache-dir --no-compile --only-binary=llama-cpp-python \
        --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu \
        "llama-cpp-python>=0.3,<1.0" && \
      python -m pip install --no-cache-dir --no-compile --prefer-binary \
        ".[document-parser,local-translation,local-learning,local-vision]"; \
    fi
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh
EXPOSE 8000
CMD ["./entrypoint.sh"]
