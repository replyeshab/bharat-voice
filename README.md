# BharatVoice

**A multilingual study workspace for notes, documents and video lessons.**

BharatVoice helps students turn class notes, scanned pages and PDFs into material they can understand and revise in their preferred language. The product is centered on one learning workflow: upload a source, review what was extracted, generate structured study notes, ask questions grounded in the material, and translate content without losing the original context.

The BharatVoice Live Chrome extension adds an experimental, segment-based translated voice-over for YouTube lectures and other supported video tabs. It captures tab audio while a video plays and plays translated speech through the browser speakers; no video upload is required. Uploaded-video dubbing is also available as a separate asynchronous workflow. See the [Chrome extension guide](extension/chrome/README.md) for installation and use.

## Student workflows

| Workflow | Current status | What it does |
|---|---|---|
| Notes and PDF intake | Implemented | Upload PDFs and scanned images, run OCR, retain private source files and extracted text. |
| Structured study summaries | Implemented prototype | Quick, detailed and exam-oriented summaries with educational concepts, formulas, examples, matrices and page context. |
| Document Q&A | Implemented prototype | Multi-document BM25 retrieval, page references, answer citations and a separate claim-verification pass. |
| Concept explanation | Partial | The learning assistant can explain retrieved concepts and formula steps when the selected material supports them. |
| Document translation | Implemented | Translate extracted text into a supported language and retain a link to the source document. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Submit a lecture video to the configured dubbing provider and retrieve a dubbed MP4; subtitle export is optional. |
| YouTube live video voice-over | Experimental | Capture active YouTube or other supported tab audio after a user action, transcribe speech, translate finalized segments and play synthesized speech while the video continues. |
| Video summaries and timestamp-grounded Q&A | Planned | Persist timestamped source transcripts and reuse the same learning assistant. |
| External search integration | Planned | Supplement document-grounded answers with clearly separated, cited external sources. |
| Visual formula/diagram understanding | Experimental prototype | Sarvam Document AI returns typed regions and bounding boxes; only formula, diagram, chart and image crops are routed to GLM-5.3 Flash. Formula transcriptions are marked as candidates and checked against source text; manual review is still required for critical work. |

**Accuracy note:** passing software tests does not establish OCR, formula, diagram, summary, translation or answer quality. The evaluation targets in [the learning quality benchmark](docs/ACCURACY_BENCHMARK.md) are proposed acceptance criteria, not measured product scores. Visual LaTeX is a candidate transcription, not a proof-checked equation. The current Q&A retriever is BM25 lexical retrieval; it is not dense, hybrid or multimodal RAG.

## Product architecture

The project deliberately reuses the existing backend and provider integrations. It does not run a separate news product, a duplicate Q&A service or a second translation stack.

~~~mermaid
flowchart TD
    A[Student source] --> B{Input type}
    B --> C[PDF / image / notes]
    B --> D[Video tab / uploaded lecture]
    C --> E[OCR and document extraction]
    D --> F[Speech transcription and translation]
    E --> G[Shared learning material]
    F --> H[Video transcript and translated audio]
    G --> I[Summaries / translation / BM25 retrieval]
    H --> J[Translated voice-over]
    I --> K[Grounded explanations and Q&A]
    H -. planned timestamp transcript .-> I
~~~

### Existing service boundaries

- **FastAPI:** authentication, upload, translation, educational summaries, learning Q&A, speech APIs, uploaded-video dubbing and the browser live-translation WebSocket.
- **PostgreSQL / SQLAlchemy / Alembic:** users, documents, processing jobs, translations and uploaded-video dubbing projects.
- **Redis / ARQ:** background OCR and uploaded-video dubbing jobs, plus request rate limiting.
- **Private storage:** source uploads and generated video/audio exports, using the configured local or S3-compatible backend.
- **Document intelligence:** optional Sarvam Document AI Parse for layout-aware OCR, reading order, tables, region tags and bounding boxes; Google Cloud Vision and optional Bodhan IndicOCR remain available for their configured language/task capabilities.
- **Language and vision models:** Sarvam 105B for study-note extraction/synthesis, Sarvam 105B Conversations for document Q&A, Sarvam Translate for translation, Sarvam Saaras/Bulbul for speech, and GLM-5.3 Flash (`glm5.3-flash`) for selected image regions. The vision model is called only for layout-classified formulas, diagrams, charts and images, with a 12-region per-document cap.
- **Next.js:** the student dashboard, upload intake, Study Workspace, material history, language settings and extension-token management.
- **Chrome Manifest V3 extension:** user-initiated tab audio capture, offscreen audio processing, WebSocket transport and translated speech playback.

See [Architecture and current implementation status](docs/ARCHITECTURE_AND_STATUS.md), [Student learning implementation plan](docs/STUDENT_LEARNING_IMPLEMENTATION_PLAN.md) and [Browser live-translation architecture](docs/BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md).

## Repository structure

~~~text
backend/
  app/
    api/              FastAPI routes
    core/             Settings, database, auth and dependencies
    evaluation/       Evaluation metrics and reporting
    models/           SQLAlchemy entities
    schemas/          API request/response models
    services/         OCR, learning retrieval, summaries, translation and speech
    worker.py         ARQ OCR and video-dubbing jobs
  alembic/            Versioned database migrations
  tests/              Backend regression and provider-contract tests
  pyproject.toml      Backend dependencies and tool configuration

frontend/
  src/app/            Next.js routes and authenticated workspace
  src/components/     Study workspace, shell, auth and shared UI
  src/lib/            API client, language registry and speech helpers

extension/chrome/     Chrome Manifest V3 live-translation extension
docs/                 Architecture, benchmark and implementation plans
~~~

## Run locally

### Requirements

- Python 3.11 or newer (CI uses Python 3.12).
- Node.js 22 or newer.
- PostgreSQL and Redis.
- API credentials for the OCR, translation and speech providers you intend to use.

### Backend

~~~bash
cd backend
python -m venv .venv
# Activate .venv for your shell
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
~~~

Configure the backend environment for PostgreSQL, Redis, private storage, authentication secrets, allowed frontend origins/hosts and the providers you plan to use. The settings are defined in `backend/app/core/config.py`.

Run database migrations and start the API:

~~~bash
alembic upgrade head
uvicorn app.main:app --reload
~~~

In a second terminal, activate the same environment and start the background worker:

~~~bash
cd backend
arq app.worker.WorkerSettings
~~~

The worker is required for queued OCR and uploaded-video dubbing jobs. The API health endpoints are `/health` and `/ready`; interactive API documentation is available at `/docs`.

### Frontend

~~~bash
cd frontend
npm ci
~~~

Set `NEXT_PUBLIC_API_URL` to the FastAPI base URL when it differs from the frontend's configured default, then run:

~~~bash
npm run dev
~~~

Quality checks:

~~~bash
npm run typecheck
npm run lint
npm run build
~~~

### Chrome extension

1. Open `chrome://extensions` in Chrome or a compatible Chromium browser.
2. Enable Developer mode and choose **Load unpacked**.
3. Select the repository's `extension/chrome` directory.
4. Sign in to BharatVoice, open **Settings**, and generate a short-lived extension token.
5. Open a YouTube lecture (or another supported video tab), open the extension popup, paste the token under Connection settings, select the target language and provide audio-processing consent.
6. Press **Start live voice-over**. The original tab audio is muted while translated speech plays; the popup can be closed while capture continues.
7. Stop the session from the popup to restore the original tab audio.

See [the step-by-step Chrome extension guide](extension/chrome/README.md) for details and limitations.

The extension uses a user-initiated tab-capture flow. It does not include provider API keys. The token is scoped to live translation and expires quickly. See the browser architecture document for the audio path and safeguards.

## Privacy, costs and limitations

- Uploaded documents and generated exports are stored in the configured private storage backend.
- Cloud OCR, translation, speech recognition, TTS and dubbing may incur provider charges. The UI requests consent for metered processing paths.
- The Chrome extension sends captured tab audio to the configured BharatVoice backend and its speech/translation providers after the user starts a session.
- YouTube live voice-over uses Chrome tab capture, not a YouTube API or video download. Playback is **segment-based**, not word-synchronized; translation or TTS can lag behind the video, and media-clock synchronization and drift correction are not yet implemented.
- Some sites, DRM-protected streams and browser policies may prevent tab audio capture. Real-browser/site compatibility must be tested.
- Live extension transcripts are not yet persisted as timestamped study notes. Video summaries, transcript search and timestamp-grounded Q&A are planned integration work.
- The learning assistant can make mistakes. Check important formulas, numerical values, units, translations and explanations against the original source.

## Tests

Run all backend tests:

~~~bash
cd backend
python -m pytest -q tests
~~~

The GitHub Actions backend job runs the backend test suite. The frontend workflow runs TypeScript checks and a Next.js production build. A passing CI job verifies those software checks for that commit; it is not a substitute for a labelled OCR/translation/learning-quality benchmark.

## Development priorities

1. Improve OCR structure and provenance for formulas, tables, matrices, images and diagrams.
2. Evaluate educational summaries against verified, multi-language ground truth.
3. Improve learning Q&A with held-out retrieval tests, reranking and transparent claim verification.
4. Persist live video transcript segments with timestamps and feed them into the same summary and Q&A workflows.
5. Reduce translated speech latency and introduce playback scheduling, buffering and drift correction.
6. Add external search with explicit source separation and citations.

The guiding rule is simple: **one student workspace, one shared learning assistant, and reusable document/video processing services.** New capabilities should extend these paths rather than create disconnected mini-products.
