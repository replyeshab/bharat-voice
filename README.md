# BharatVoice

**Multilingual document intelligence for learning and accessibility.**

BharatVoice turns PDFs, scanned pages, images, and educational material into searchable, translated, and source-grounded knowledge. It brings OCR, multilingual translation, structured study notes, document Q&A, and speech experiences together in one platform—with a focus on preserving the connection between an AI-generated explanation and the source it came from.

<p align="left">
  <a href="https://bharat-voice-sigma.vercel.app/"><strong>Live demo</strong></a> ·
  <a href="docs/ARCHITECTURE_AND_STATUS.md">Architecture & project status</a> ·
  <a href="backend/EVALUATION.md">RAG evaluation</a>
</p>

[![Backend tests](https://github.com/replyeshab/bharat-voice/actions/workflows/backend-ocr-tests.yml/badge.svg)](https://github.com/replyeshab/bharat-voice/actions/workflows/backend-ocr-tests.yml)
[![Frontend checks](https://github.com/replyeshab/bharat-voice/actions/workflows/frontend-checks.yml/badge.svg)](https://github.com/replyeshab/bharat-voice/actions/workflows/frontend-checks.yml)

---

## Why BharatVoice

Important knowledge is often locked inside scanned documents, regional-language publications, and long educational material. BharatVoice is designed to make that information easier to access without losing the original evidence.

The core product principles are:

- **Language access:** translate supported content into the reader's preferred language.
- **Source traceability:** keep page-level context and citations attached to extracted knowledge.
- **Grounded answers:** retrieve evidence from selected documents and verify answer claims against cited passages.
- **Honest uncertainty:** expose OCR and extraction limitations instead of presenting uncertain text as fact.
- **Reusable pipelines:** use the same document foundation for reading, summarization, translation, and Q&A rather than creating disconnected upload flows.

## Product capabilities

| Capability | Current state | What it does |
|---|---|---|
| Document ingestion | Implemented | Accepts PDFs and images; reuses embedded text in searchable PDFs and OCR for scanned pages. |
| OCR | Implemented | Google Cloud Vision for document/scene OCR, with optional Bodhan IndicOCR for supported document languages. |
| Multilingual translation | Implemented | Uses Sarvam Translate for supported source/target language pairs. |
| Learning Studio | Implemented prototype | Generates Quick Revision, Detailed Concept, and Exam-Oriented study summaries. |
| Structured extraction | Implemented prototype; accuracy work ongoing | Extracts concepts, definitions, formulas, processes, examples and tables with page provenance and uncertainty handling. |
| Document Q&A | Implemented prototype | Answers questions over selected uploads using page-aware BM25 retrieval and citation checks. |
| News accessibility | Implemented workflow | Organizes OCR content into news stories and a separate advertisement directory. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Produces a dubbed video and, when available, an SRT subtitle export through Sarvam Dubbing. |
| Browser live translation | Experimental Chrome extension | Translates speech from a user-selected browser tab using a segment-based audio pipeline. |
| Diagram-aware retrieval and visual Q&A | Planned | Connects original figure crops, page coordinates, visual evidence and retrieved text. |
| Timestamp-grounded video notes and synchronized live dubbing | Planned | Adds lecture notes, timestamp citations and media-clock-aware playback. |

**Accuracy comes before feature count.** Formula and matrix fidelity, OCR quality, multilingual retrieval, citation correctness, and provider failure handling are active engineering priorities. The presence of a code path does not mean that it has passed a representative real-world accuracy benchmark or is enabled on the public demo.

## How it works

~~~mermaid
flowchart TD
    A[PDF, scan or image] --> B{Text source}
    B -->|Searchable PDF| C[Embedded text extraction]
    B -->|Scanned page or image| D[Consent-gated OCR]
    C --> E[Page-aware document text]
    D --> E
    E --> F{Reader workflow}
    F --> G[Translation]
    F --> H[Structured study-note extraction]
    F --> I[BM25 retrieval and document Q&A]
    F --> J[News and advertisement extraction]
    H --> K[Grounded summaries with source pages]
    I --> L[Answer with citations and claim checks]
~~~

The document pipeline is shared across reading and learning workflows. Source text remains distinct from translated or generated content so users can inspect the original material when an OCR or translation result needs correction.

### OCR and document handling

- Searchable PDFs use their embedded text layer when it contains usable text.
- Scanned PDFs are rendered page by page for OCR.
- Google Vision supports document OCR and scene-text OCR.
- Bodhan IndicOCR is an optional hosted, metered document OCR provider.
- Page order is retained in extracted text.
- Upload limits and language availability depend on the current backend configuration and selected provider.

### Translation and language support

BharatVoice integrates Sarvam Translate and exposes supported language choices through the backend language registry. The configured providers do not cover every Indian language or dialect equally. Script compatibility is not proof of language-level accuracy; low-resource language support must be evaluated with native-speaker-reviewed examples.

### Grounded learning and Q&A

- Study summaries are generated from extracted source text, not from a translated copy treated as ground truth.
- Structured extraction retains page provenance and supports explicit uncertainty when notation or source text is unclear.
- Document Q&A uses page-aware lexical BM25 retrieval, followed by citation validation and a claim-support check.
- Current learning Q&A is **not** dense-vector, hybrid, or multimodal retrieval. Those are future improvements, not current capabilities.

### Video and speech

- Uploaded-video dubbing is an asynchronous workflow that uses the configured ARQ worker and Sarvam Dubbing provider.
- The Chrome extension is an experimental, user-started tab-audio translation prototype. It processes finalized speech segments and plays translated audio sequentially; it does not promise word-level synchronization or lip-sync.
- Video-grounded study notes, timestamp Q&A, and synchronized live dubbing are not yet implemented.

## Architecture

| Layer | Technologies |
|---|---|
| Web application | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Framer Motion |
| API | Python, FastAPI, Pydantic 2 |
| Persistence | PostgreSQL, SQLAlchemy async, Alembic |
| Background work | Redis, ARQ |
| OCR and documents | Google Cloud Vision, optional Bodhan IndicOCR, PyMuPDF, Pillow |
| Language and speech services | Sarvam Translate, Saaras, Bulbul; optional provider integrations |
| File storage | Local development storage or S3-compatible private object storage |
| Deployment | Vercel frontend; Render or another Python host for API and worker |

The API and worker must share the same database, Redis, storage configuration, and required provider credentials. Local container disk is not shared between separate services and may be ephemeral; use private object storage for a split API/worker deployment.

See [Architecture and project status](docs/ARCHITECTURE_AND_STATUS.md) for system diagrams, current-vs-planned boundaries, and the prioritized engineering roadmap.

## Run locally

### Prerequisites

- Python 3.11 or newer (Python 3.12 is used in CI)
- Node.js 22 LTS recommended
- PostgreSQL
- Redis
- Google Cloud Vision credentials for Google OCR, or Bodhan credentials if using that optional provider
- Sarvam API credentials for translation, chat, and speech features

### 1. Configure the backend

From the repository root:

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
SARVAM_CHAT_MODEL=sarvam-105b
SARVAM_CONVERSATION_MODEL=sarvam-105b-conversations
SARVAM_API_BASE_URL=https://api.sarvam.ai

STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=./var/uploads

# Optional hosted, metered OCR / speech provider
# BODHAN_API_KEY=your_bodhan_api_key
BODHAN_API_BASE_URL=https://api.bodhan.ai/v1

FRONTEND_URL=http://localhost:3000
~~~

Do not commit real credentials. Keep provider keys on the backend; never expose them through frontend environment variables. Some optional features require additional settings, such as email delivery or S3-compatible storage.

Apply migrations and start the API:

~~~bash
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
~~~

In a second backend terminal, start the ARQ worker when testing queued OCR/video jobs:

~~~bash
cd backend
# Activate the same virtual environment first.
arq app.worker.WorkerSettings
~~~

### 2. Start the frontend

In another terminal:

~~~bash
cd frontend
npm install
npm run dev
~~~

Open [http://localhost:3000](http://localhost:3000). The frontend uses same-origin /api/v1 requests; configure the backend rewrite target in frontend/next.config.ts for your local API.

### 3. Verify the services

- API health: GET http://localhost:8000/health
- API readiness: GET http://localhost:8000/ready
- API language registry: GET http://localhost:8000/api/v1/languages
- Interactive API docs: http://localhost:8000/docs

Readiness checks the database and Redis. A healthy API process alone does not mean that external OCR, translation, speech, or dubbing providers are configured.

## Tests and evaluation

### Backend regression suite

From backend/:

~~~bash
python -m pytest -q tests
~~~

### Frontend checks

From frontend/:

~~~bash
npm run typecheck
npm run lint
npm run build
~~~

### Retrieval evaluation

The offline RAG evaluation harness reports Precision@k, Recall@k, MRR@k, NDCG@k, measured retrieval latency, and separately aggregates human-reviewed faithfulness, answer relevance, and citation-support labels.

From backend/:

~~~bash
python -c "from app.evaluation.metrics import evaluate_jsonl; import json; print(json.dumps(evaluate_jsonl('tests/fixtures/rag_eval.jsonl', k=5), indent=2))"
~~~

See [backend/EVALUATION.md](backend/EVALUATION.md) for the JSONL schema and evaluation protocol.

**Important:** unit tests and retrieval metrics do not certify OCR character accuracy, translation quality, formula correctness, speech naturalness, or factual completeness. Those require task-specific held-out datasets, human ground truth, and per-language reporting. Do not treat model-generated review labels as human evaluation.

## Optional: multilingual embedding research

The repository includes offline scripts under backend/training/ for generating candidate question/passage pairs and fine-tuning a multilingual E5 bi-encoder. This is a research workflow—not part of API startup and not a deployed retrieval model.

Install the optional dependencies in the backend virtual environment:

~~~bash
pip install groq sentence-transformers torch
~~~

Prepare a reviewed chunks.jsonl file with one record per source chunk:

~~~json
{"source_id":"bn-report-01","chunk_id":"page-2-block-4","language":"bn","text":"..."}
~~~

Generate weakly supervised candidate pairs (requires GROQ_API_KEY):

~~~bash
python training/build_pairs.py --input chunks.jsonl --output candidate_pairs.jsonl
~~~

Review and correct the generated questions before training. Then fine-tune using the reviewed pairs:

~~~bash
python training/train_embeddings.py --data reviewed_pairs.jsonl --epochs 1
~~~

Keep all chunks from a source document in the same split. Evaluate the resulting model on a manually labelled, held-out set by language; compare retrieval quality, latency, and memory with the baseline before considering integration. No trained weights or quality improvement are implied by these scripts.

## Optional: Chrome live-translation extension

The experimental Manifest V3 extension lives in extension/chrome/.

1. Deploy the backend with live translation configured and SARVAM_API_KEY set.
2. In Chrome, sign in to BharatVoice and open **Settings → Connect BharatVoice Live**.
3. Generate a temporary extension token (it expires after five minutes).
4. Open chrome://extensions, enable **Developer mode**, and choose **Load unpacked**.
5. Select the extension/chrome/ directory.
6. Open the extension popup, paste the token, select a target language, and confirm audio-processing consent.
7. Open a supported video tab and start translation.

The extension targets Chrome/Chromium 116+. It captures only the selected tab after the user starts a session. Captured audio is streamed to the configured backend and speech providers; the prototype does not persist a raw recording. Protected media and some sites may restrict capture. Translation is segment-based and may lag behind the video.

## Security, privacy, and provider costs

- Keep API keys and signing secrets on the server.
- Document OCR and speech features may send user-provided content to configured third-party providers after the relevant user action and consent.
- Bodhan OCR/TTS and Sarvam dubbing are hosted services that may incur usage charges. Check provider pricing, quotas, and account terms before enabling them.
- Use private object storage for production uploads and outputs.
- Configure production SECRET_KEY, allowed hosts, CORS origins, rate limiting, retention, and monitoring deliberately.
- Never upload private or sensitive documents to external model-training workflows without permission.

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
├── extension/
│   └── chrome/              # Experimental Chrome extension
└── docs/                    # Architecture and feature-specific design notes
~~~

## Roadmap

1. **Accuracy foundation:** benchmark OCR and structured extraction; improve formula/matrix fidelity, provenance, uncertainty handling, and failure recovery.
2. **Robust document pipeline:** preserve layout regions and page coordinates; make ingestion resilient and observable.
3. **Multilingual retrieval:** evaluate dense embeddings, hybrid retrieval, reranking, and abstention against the BM25 baseline.
4. **Visual understanding:** retrieve original diagrams and figures alongside text and cite both.
5. **Video learning:** reuse document summarization and Q&A foundations for uploaded videos and timestamp-grounded lecture notes.
6. **Experience refinement:** prioritize UI/UX improvements after core workflows meet measurable quality and reliability targets.

## Contributing

Issues and pull requests are welcome. For substantial changes, include:

- the user problem and expected behavior;
- affected pipeline stages and provider dependencies;
- tests for success, malformed input, and provider failure paths;
- evaluation evidence for any accuracy or performance claim;
- clear notes distinguishing implemented behavior from future work.

---

BharatVoice is an evolving engineering project. Its goal is not simply to generate summaries—it is to make multilingual information more accessible while keeping the source, limitations, and uncertainty visible.
