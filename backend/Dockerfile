FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
ARG INSTALL_MATH_OCR=false
RUN pip install --upgrade pip && \
    if [ "$INSTALL_MATH_OCR" = "true" ]; then pip install ".[math-ocr]"; \
    else pip install .; fi
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
EXPOSE 8000
# Ensure Neon tables exist before the API accepts registration/login requests.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
