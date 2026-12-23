# BharatVoice

**A multilingual newspaper reader for clear, accessible news.**

BharatVoice turns newspaper PDFs into readable, source-grounded news digests. Upload an edition, extract its pages, understand the main stories, separate editorial content from advertisements, translate the news into supported Indian languages, listen to it, and ask questions with page references.

The product is focused on **news reading and accessibility**. It is not an ed-tech platform, course workspace, lesson tutor, exam-preparation tool, or video-learning product.

## Newspaper reader experience

1. **Upload** a newspaper PDF or scanned pages.
2. **Extract** text and page structure while preserving the original document as evidence.
3. **Summarise** the main headlines and individual stories in a concise or detailed digest.
4. **Separate** news articles from advertisements and classifieds, retaining page references and flagging uncertain classifications.
5. **Translate** selected stories and summaries into supported Indian languages.
6. **Listen** to summaries, translations and answers with text-to-speech.
7. **Ask BharatVoice** questions about the uploaded edition and receive answers grounded in the extracted pages.

## Implementation status

The current restoration branch updates the product positioning and newspaper-reader interface, reuses the existing OCR/document pipeline, and wires read-aloud and microphone question capture into the existing speech endpoints.

The following are **not yet complete** and must not be represented as shipped:
- Dedicated newspaper article segmentation and editorial summarisation.
- Reliable advertisement/classified detection and separate indexing.
- End-to-end multilingual quality evaluation and language-specific voice testing.

The existing extractive summary and document-Q&A services are being reused as an interim foundation. They still need newspaper-specific logic and evaluation before the product can claim editorial-quality news understanding. Existing video/lesson functionality is outside the newspaper product and is not part of its user-facing workflow.

## Architecture

- **Frontend:** Next.js, TypeScript and Tailwind-based workspace.
- **API:** FastAPI for authentication, uploads, OCR status, document summaries, Q&A, translation and speech.
- **Database:** PostgreSQL with SQLAlchemy and Alembic.
- **Background processing:** Redis and ARQ workers for document extraction.
- **Private storage:** S3-compatible Backblaze B2 for source documents and model archives.
- **OCR/layout:** local document parsing with PaddleOCR-VL / PP-DocLayoutV4 in the high-capability profile; a lightweight Tesseract profile is available for constrained CPU deployments.
- **Translation and speech:** existing language registry and configured translation, speech-to-text and text-to-speech services.

No new paid provider or GPU dependency is introduced by the newspaper UI restoration. Actual model requirements depend on the selected OCR/translation deployment profile; do not bypass worker readiness checks to force an under-provisioned deployment online.

## Repository layout

~~~text
backend/
  app/api/        FastAPI routes
  app/core/       Configuration, database, authentication
  app/models/     SQLAlchemy models
  app/schemas/    API schemas
  app/services/   OCR, document retrieval, summaries, translation, speech
  app/worker.py   ARQ background worker
  tests/          Backend tests
frontend/
  src/app/        Public site and authenticated newspaper workspace
  src/components/ Newspaper reader, OCR upload, Q&A, translation and shared UI
  src/lib/         API client and language registry
docs/              Architecture, accuracy and deployment documentation
~~~

## Run locally

### Requirements
- Python 3.11+
- Node.js 22+
- PostgreSQL
- Redis

### Backend

~~~bash
cd backend
python -m venv .venv
# Activate the virtual environment
python -m pip install --upgrade pip
python -m pip install -e ".[dev,document-parser,local-translation,local-learning,local-vision]"
alembic upgrade head
uvicorn app.main:app --reload
~~~

In a second terminal, start the background worker:

~~~bash
cd backend
arq app.worker.WorkerSettings
~~~

Configure the database, Redis, authentication secrets, allowed frontend origins, private Backblaze B2 storage and the model bundles required by the selected OCR profile. See [local model provisioning](docs/LOCAL_MODEL_PROVISIONING.md) and [production readiness](docs/PRODUCTION_READINESS.md).

### Frontend

~~~bash
cd frontend
npm install
npm run dev
~~~

Set the frontend API base URL and authentication configuration for your local backend.

## Accuracy and privacy

- Original uploads and OCR source text should remain available as evidence; generated summaries and translations must not silently overwrite them.
- Answers should cite the source newspaper and page where possible.
- Uncertain OCR, article boundaries and ad classifications must be labelled for review rather than guessed.
- A passing test suite does not prove summary, OCR, translation or classification quality. Measure quality against a held-out, human-reviewed newspaper corpus.
- Keep uploads private, protect credentials, and never commit model weights or secrets.

See [architecture and status](docs/ARCHITECTURE_AND_STATUS.md), [accuracy benchmark](docs/ACCURACY_BENCHMARK.md), [local model provisioning](docs/LOCAL_MODEL_PROVISIONING.md) and [production readiness](docs/PRODUCTION_READINESS.md).
