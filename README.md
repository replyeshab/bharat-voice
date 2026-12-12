# BharatVoice

**Knowledge, in your language.**

BharatVoice is a multilingual document-intelligence and accessibility platform. It turns PDFs, scanned notes, images, and educational material into searchable, translated, and source-grounded learning resources. It combines OCR, multilingual translation, structured study notes, document Q&A, news accessibility, and speech workflows.

<p>
  <a href="https://bharat-voice-sigma.vercel.app/"><strong>Live demo</strong></a> ·
  <a href="docs/ARCHITECTURE_AND_STATUS.md">Architecture & implementation status</a> ·
  <a href="docs/ACCURACY_BENCHMARK.md">Accuracy benchmark & test criteria</a> ·
  <a href="backend/EVALUATION.md">Retrieval evaluation</a>
</p>

[![Backend tests](https://github.com/replyeshab/bharat-voice/actions/workflows/backend-ocr-tests.yml/badge.svg)](https://github.com/replyeshab/bharat-voice/actions/workflows/backend-ocr-tests.yml)
[![Frontend checks](https://github.com/replyeshab/bharat-voice/actions/workflows/frontend-checks.yml/badge.svg)](https://github.com/replyeshab/bharat-voice/actions/workflows/frontend-checks.yml)

---

## The problem

Useful knowledge is often locked inside scanned documents, regional-language publications, and long educational material. OCR errors, translation drift, missing context, and unsupported AI-generated explanations make that knowledge difficult to trust.

BharatVoice is built around five principles:

- **Language access:** make supported material readable in a learner's preferred language.
- **Evidence first:** retain source pages and distinguish original text from translated/generated content.
- **Grounded answers:** retrieve evidence from uploaded documents and validate citations.
- **Honest uncertainty:** do not silently invent unreadable words, formula symbols, matrix entries, or missing facts.
- **Reusable infrastructure:** use the same document pipeline for reading, translation, summarization, and Q&A.

## Product capabilities

| Capability | Status | Description |
|---|---|---|
| PDF/image ingestion | Implemented | Searchable PDFs use embedded text; scanned PDFs and images use OCR. |
| Document and scene OCR | Implemented | Google Cloud Vision; optional hosted Bodhan IndicOCR for supported document languages. |
| Multilingual translation | Implemented | Sarvam Translate for supported language pairs. |
| Newspaper accessibility | Implemented workflow | OCR, story extraction, advertisement separation, translated reading and speech features. |
| Learning Studio | Implemented prototype | Quick Revision, Detailed Concept, and Exam-Oriented study summaries. |
| Structured study extraction | Prototype; accuracy work ongoing | Concepts, definitions, formulas, processes, worked examples and tables with page provenance. Matrix extraction is being strengthened and must be benchmarked. |
| Document Q&A | Implemented prototype | Page-aware BM25 retrieval, follow-up questions and citation checks. It is lexical retrieval today, not dense-vector or multimodal RAG. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Sarvam Dubbing through an ARQ worker; SRT export is optional when provided. |
| Browser live translation | Experimental Chrome extension | User-started, segment-based tab-audio translation. It is not timestamp-synchronized or lip-synced. |
| Diagram retrieval, inline source figures and visual Q&A | Planned | Requires layout/region extraction, figure crops, visual retrieval and evidence evaluation. |
| Timestamped lecture notes and synchronized live dubbing | Planned | Requires timestamped transcripts and media-clock-aware playback. |

**Important:** “Implemented” means a repository code path exists. It does not guarantee that the public deployment has the required credentials, worker, storage, quotas, or provider availability. Accuracy claims require representative held-out data and human-reviewed ground truth.

## How the platform works

~~~mermaid
flowchart TD
    A[PDF, scan, image or newspaper] --> B{Text source}
    B -->|Searchable PDF| C[Embedded text extraction]
    B -->|Scanned page / image| D[OCR provider]
    C --> E[Page-aware source text]
    D --> E
    E --> F{Workflow}
    F --> G[Translation]
    F --> H[Structured study extraction]
    F --> I[BM25 document retrieval]
    F --> J[News and advertisement extraction]
    H --> K[Study notes with page references]
    I --> L[Document-grounded answer and citations]
~~~

### Document and OCR pipeline

- Searchable PDFs use their existing text layer when usable.
- Scanned PDFs are rendered and processed page by page.
- Google Vision supports document OCR and scene-text OCR.
- Bodhan IndicOCR is an optional hosted, metered document OCR provider.
- Page order is retained in the extracted text.
- OCR quality varies by language, font, image quality, layout and provider. Verify important names, dates, amounts, symbols and technical notation against the original.

### Translation and study notes

- Translation remains a core capability, not an optional add-on.
- Source text and translated/generated text are kept conceptually separate.
- The Learning Studio offers Quick Revision, Detailed Concept and Exam-Oriented summary modes.
- Structured extraction carries source-page provenance and explicit uncertainty.
- Formula and matrix fidelity are active accuracy priorities. Current prompt/parser improvements do not replace visual equation OCR or layout-aware region persistence.

### Document Q&A

- Learning Q&A currently uses page-aware lexical BM25 retrieval.
- Answers include page references and pass through citation/claim-support checks.
- Dense embeddings, hybrid retrieval, reranking and multimodal retrieval are future work—not current capabilities.

### Video and speech

- Uploaded-video dubbing is an asynchronous provider workflow.
- The experimental Chrome extension captures a selected tab only after the user starts a session and grants consent.
- Live translation processes finalized speech segments and plays translated audio sequentially. Expect delay; it does not promise word-level synchronization or lip-sync.
- Video-grounded lecture notes, timestamp citations and synchronized live dubbing remain planned.

## Architecture and technology

| Layer | Technologies |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Framer Motion |
| API | Python, FastAPI, Pydantic |
| Database and migrations | PostgreSQL, SQLAlchemy async, Alembic |
| Background jobs | Redis, ARQ |
| Document processing | PyMuPDF, Pillow, Google Cloud Vision, optional Bodhan |
| Language and speech | Sarvam Translate, chat, Saaras STT, Bulbul TTS, Sarvam Dubbing |
| Storage | Local development storage or S3-compatible private object storage |
| Deployment | Vercel frontend; API and worker on Render or another Python host |

The API and worker must share database, Redis and storage configuration. Local disk is not a shared durable store between separate service instances; use private object storage for a split deployment.

See [Architecture and implementation status](docs/ARCHITECTURE_AND_STATUS.md) for current/planned diagrams, component boundaries, operational dependencies and milestones.

## Run locally

### Prerequisites

- Python 3.11+ (CI currently uses Python 3.12)
- Node.js 22+
- PostgreSQL
- Redis
- Google Cloud Vision credentials or Bodhan credentials for the selected OCR path
- Sarvam API credentials for translation, chat and speech features

### 1. Backend

~~~bash
cd backend
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -e ".[dev]"
~~~

Create backend/.env:

~~~dotenv
APP_ENV=development
SECRET_KEY=replace-with-a-random-secret-of-at-least-32-characters
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@localhost:5432/DB_NAME
REDIS_URL=redis://localhost:6379/0
CORS_ORIGINS=http://localhost:3000
ALLOWED_HOSTS=localhost,127.0.0.1

GOOGLE_CLOUD_VISION_API_KEY=your_google_vision_key
SARVAM_API_KEY=your_sarvam_key
SARVAM_API_BASE_URL=https://api.sarvam.ai

STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=./var/uploads
FRONTEND_URL=http://localhost:3000

# Optional provider
# BODHAN_API_KEY=your_bodhan_api_key
~~~

Never commit real credentials or expose provider keys in frontend variables. Additional optional capabilities may require email or S3-compatible storage settings.

Apply migrations and start the API:

~~~bash
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
~~~

For queued OCR/video workflows, start a second terminal with the same virtual environment:

~~~bash
cd backend
arq app.worker.WorkerSettings
~~~

### 2. Frontend

~~~bash
cd frontend
npm install
npm run dev
~~~

Open http://localhost:3000. Configure the API rewrite in frontend/next.config.ts to point to the local backend if it is not already set for your environment.

### 3. Health endpoints

- GET http://localhost:8000/health — API process health.
- GET http://localhost:8000/ready — database and Redis readiness.
- GET http://localhost:8000/api/v1/languages — configured language registry.
- http://localhost:8000/docs — interactive API documentation.

A healthy API process does not prove external OCR, translation, speech or dubbing providers are configured.

## Testing and measurable quality

### Run the automated checks

From backend/:

~~~bash
python -m pytest -q tests
~~~

For the focused structured-extraction suite:

~~~bash
python -m pytest -q tests/test_education_summarizer.py
~~~

From frontend/:

~~~bash
npm run typecheck
npm run lint
npm run build
~~~

### Quality evaluation

The retrieval harness reports Precision@k, Recall@k, MRR@k, NDCG@k, retrieval latency, and human-reviewed faithfulness, answer relevance and citation support.

From backend/:

~~~bash
python -c "from app.evaluation.metrics import evaluate_jsonl; import json; print(json.dumps(evaluate_jsonl('tests/fixtures/rag_eval.jsonl', k=5), indent=2))"
~~~

See [backend/EVALUATION.md](backend/EVALUATION.md) for the JSONL format and review protocol. See [Accuracy benchmark and test criteria](docs/ACCURACY_BENCHMARK.md) for OCR, formula, matrix, translation, citation, retrieval and reliability measurements.

Unit tests verify software contracts; they cannot establish real-world OCR, translation or formula accuracy. Those require a consented, manually labelled benchmark and per-language reporting.

## Optional research: multilingual embeddings

backend/training/ contains scripts for generating candidate question/passage pairs and fine-tuning a multilingual E5 bi-encoder. This is an offline research workflow, not part of API startup and not a deployed retrieval model.

~~~bash
cd backend
pip install groq sentence-transformers torch
~~~

Prepare a JSONL file with one record per document chunk:

~~~json
{"source_id":"bn-report-01","chunk_id":"page-2-block-4","language":"bn","text":"..."}
~~~

Generate candidate pairs with GROQ_API_KEY set:

~~~bash
python training/build_pairs.py --input chunks.jsonl --output candidate_pairs.jsonl
~~~

Review and correct every generated pair before training:

~~~bash
python training/train_embeddings.py --data reviewed_pairs.jsonl --epochs 1
~~~

Keep all chunks from a source document in the same split. Evaluate per language on manually labelled held-out questions; compare Recall@k, MRR@k, NDCG@k, latency and memory against BM25 before integration. These scripts do not imply that a model has been trained or that retrieval quality has improved.

## Optional: Chrome live-translation extension

The experimental Manifest V3 extension is in extension/chrome/.

1. Deploy the backend with live translation configured and SARVAM_API_KEY set.
2. In Chrome, sign in to BharatVoice and open **Settings → Connect BharatVoice Live**.
3. Generate a temporary extension token.
4. Open chrome://extensions, enable Developer mode, and select **Load unpacked**.
5. Choose the extension/chrome/ directory.
6. Open the extension popup, paste the token, select a target language and confirm audio-processing consent.
7. Open a supported video tab and start translation.

The prototype targets Chrome/Chromium 116+. Protected media and some sites may restrict capture. Audio is streamed to the configured backend/providers for processing. Translation is segment-based and may lag behind the source video.

## Security, privacy and costs

- Keep API keys and signing secrets on the server.
- OCR and speech processing may send user-provided content to configured third-party providers after the relevant user action and consent.
- Hosted OCR, TTS and dubbing services may incur charges; check provider pricing, quotas and account terms.
- Use private object storage for production uploads and outputs.
- Configure production secrets, allowed hosts, CORS, rate limits, retention and monitoring deliberately.
- Do not send private or sensitive documents to external training workflows without permission.

## Repository layout

~~~text
.
├── backend/
│   ├── app/                 # FastAPI routes, models, services and worker
│   ├── alembic/             # Database migrations
│   ├── tests/               # Backend regression tests
│   ├── training/            # Optional embedding research scripts
│   └── EVALUATION.md        # Retrieval evaluation protocol
├── frontend/                # Next.js application
├── extension/chrome/        # Experimental Chrome extension
└── docs/                    # Architecture and accuracy documentation
~~~

## Roadmap

1. **Accuracy foundation:** benchmark OCR and structured extraction; improve formula/matrix fidelity, source provenance, uncertainty handling and failure recovery.
2. **Robust ingestion:** preserve page layout regions, bounding boxes and original figure crops.
3. **Multilingual retrieval:** evaluate dense embeddings, hybrid retrieval and reranking against the BM25 baseline.
4. **Visual understanding:** retrieve original diagrams alongside text and cite both.
5. **Video learning:** reuse the document pipeline for timestamp-grounded lecture notes and Q&A.
6. **Experience refinement:** prioritize UI/UX once core workflows meet measurable quality and reliability targets.

## Contributing

Issues and pull requests are welcome. For substantial changes, include the user problem, affected pipeline stages, tests for success and failure paths, evaluation evidence for accuracy/performance claims, and a clear distinction between implemented behavior and future work.

---

BharatVoice is evolving toward a simple standard: make multilingual knowledge easier to access without hiding its source, uncertainty or limitations.
