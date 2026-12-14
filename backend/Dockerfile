FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 tesseract-ocr tesseract-ocr-osd tesseract-ocr-eng tesseract-ocr-ben tesseract-ocr-hin tesseract-ocr-guj tesseract-ocr-kan tesseract-ocr-mal tesseract-ocr-mar tesseract-ocr-ori tesseract-ocr-pan tesseract-ocr-tam tesseract-ocr-tel tesseract-ocr-urd tesseract-ocr-san && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
ARG INSTALL_MATH_OCR=false
ARG INSTALL_HANDWRITING_OCR=false
RUN pip install --upgrade pip && \
    if [ "$INSTALL_MATH_OCR" = "true" ] && [ "$INSTALL_HANDWRITING_OCR" = "true" ]; then pip install ".[math-ocr,handwriting-ocr]"; \
    elif [ "$INSTALL_MATH_OCR" = "true" ]; then pip install ".[math-ocr]"; \
    elif [ "$INSTALL_HANDWRITING_OCR" = "true" ]; then pip install ".[handwriting-ocr]"; \
    else pip install .; fi
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh
EXPOSE 8000
# Migrate once, then keep the API and ARQ worker alive in the same web container.
CMD ["./entrypoint.sh"]
