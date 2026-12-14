FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \\\n    tesseract-ocr tesseract-ocr-eng tesseract-ocr-ben tesseract-ocr-hin \\\n    tesseract-ocr-guj tesseract-ocr-kan tesseract-ocr-mal tesseract-ocr-mar \\\n    tesseract-ocr-ori tesseract-ocr-pan tesseract-ocr-tam tesseract-ocr-tel \\\n    tesseract-ocr-urd tesseract-ocr-san \\\n    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .
COPY app ./app
CMD ["arq", "app.worker.WorkerSettings"]
