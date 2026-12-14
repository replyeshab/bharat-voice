# BharatVoice

**A multilingual study workspace for notes, documents and video lessons.**

BharatVoice helps students turn class notes, scanned pages and PDFs into material they can understand and revise in their preferred language. The product is centered on one learning workflow: upload a source, review what was extracted, generate structured study notes, ask questions grounded in the material, and translate content without losing the original context.

The BharatVoice Live Chrome extension adds an experimental, segment-based translated voice-over for YouTube lectures and other supported video tabs. It captures tab audio while a video plays and plays translated speech through the browser speakers; no video upload is required. Uploaded-video dubbing is also available as a separate asynchronous workflow. See the [Chrome extension guide](extension/chrome/README.md) for installation and use.

## Student workflows

| Workflow | Current status | What it does |
|---|---|---|
| Notes and image intake | Implemented prototype | Upload PDFs, PNG, JPG/JPEG, WebP, BMP, GIF and TIFF images to private storage, enqueue OCR in Redis/ARQ, preserve extracted text and show processing/failure/retry states. Multi-page TIFF uploads retain page boundaries; animated GIFs use the first frame. |
| Structured study summaries | Implemented prototype | Quick, detailed and exam-oriented summaries with educational concepts, formulas, examples, matrices and page context. |
| Document Q&A | Implemented prototype | Multi-document BM25 retrieval, page references, answer citations and a separate claim-verification pass. |
| Concept explanation | Partial | The learning assistant can explain retrieved concepts and formula steps when the selected material supports them. |
| Document translation | Implemented | Translate extracted text into a supported language and retain a link to the source document. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Submit a lecture video to the configured dubbing provider and retrieve a dubbed MP4; subtitle export is optional. |
| YouTube live video voice-over | Experimental | Capture active YouTube or other supported tab audio after a user action, transcribe speech, save finalized transcript segments with audio-relative offsets after explicit consent, translate finalized segments and play synthesized speech while the video continues. |
| Video summaries and transcript-grounded Q&A | Implemented prototype | Summarize saved live-video transcripts and answer questions with model-verified citations to captured-audio offsets. Offsets are not synchronized to the video media clock. |
| External search integration | Planned | Supplement document-grounded answers with clearly separated, cited external sources. |
| Visual formula/diagram understanding | Implemented prototype · opt-in layout model | Preserve page layout, detect candidate formula/figure/table regions, inspect selected crops with a vision model, and keep unverified candidates separate from OCR text. Requires the optional Pix2Text extra for local DocLayout-YOLO/MFD/MFR detection. |

**Image intake:** raster uploads are normalized to bounded, orientation-correct image pages before provider processing. PNG, JPEG, WebP, BMP, GIF and TIFF are accepted; multi-page TIFF pages are preserved, while GIF uses its first frame. SVG and other vector formats are intentionally not accepted as untrusted active content.

**Accuracy note:** passing software tests does not establish OCR, summary, translation or answer quality. Visual formula and figure interpretations are candidates that remain unverified until checked against the source page. The evaluation targets in [the learning quality benchmark](docs/ACCURACY_BENCHMARK.md) are proposed acceptance criteria, not measured product scores. The current Q&A retriever is BM25 lexical retrieval; it is not dense, hybrid or multimodal RAG.

### Layout-aware document and math understanding

BharatVoice keeps the original upload in private storage and keeps OCR text separate
from machine-generated visual interpretations. The current prototype uses a selective
pipeline rather than sending every page to a vision model:

1. **Document parsing:** Sarvam Vision Document AI Parse extracts structured JSON
   blocks, reading order, page dimensions, normalized bounding boxes and block
   confidence. Parse jobs are split into batches of at most 20 pages.
2. **Region detection:** PyMuPDF detects embedded page images and vector-heavy
   regions. When the optional local layout model is enabled, Pix2Text runs its
   DocLayout-YOLO page layout and MFD/MFR formula detection on a bounded number of
   pages. Formula, figure and table candidates retain their source page and box.
3. **Selective visual inspection:** only a bounded number of candidate crops are sent
   to Sarvam's image-capable `glm5.3-flash` model. Nearby OCR is supplied as context,
   not treated as proof. The model returns visible labels, structural descriptions,
   mathematical transcription candidates and uncertainties.
4. **Study synthesis:** Sarvam `sarvam-105b` synthesizes the structured text and
   visual observations into Quick Revision, Detailed Concept Notes or Exam-Oriented
   Notes. It is instructed not to present unverified image transcriptions as exact
   formulas.
5. **Review:** Pix2Text and VLM equation outputs are shown separately. Agreement
   between two model candidates is a useful signal, not mathematical verification.
   The original page remains the authority.

The layout parser's generic tags are not assumed to be equation or diagram labels.
The local Pix2Text route is optional because model weights are downloaded on first
use and can be expensive on a small CPU host. It is disabled by default.

To enable the local math/layout route on a backend that has enough memory and disk:

```bash
cd backend
python -m pip install -e ".[math-ocr]"
```

For Docker deployments, build the backend image with
`--build-arg INSTALL_MATH_OCR=true` so the optional package is installed. Keep
`MATH_OCR_ENABLED=false` until the runtime has enough memory and disk for the
first model-weight download.

Set these backend environment variables (in addition to the existing
`SARVAM_API_KEY`):

```dotenv
SARVAM_VISION_MODEL=glm5.3-flash
SARVAM_VISION_MAX_REGIONS=6
MATH_OCR_ENABLED=true
MATH_OCR_DEVICE=cpu
MATH_OCR_MAX_PAGES=8
```

The VLM region budget is capped at 12 per summary request; the default is 6.
The local full-page layout pass is capped at 20 pages and defaults to 8 selected
pages. Documents without the optional extra still retain Sarvam structured OCR and
the native PDF image/vector detection path. Provider calls may incur charges.

This prototype does **not** yet claim LaTeX exact-match accuracy, diagram accuracy,
or latency savings. Math-to-speech normalization and formula-preserving translation
for un-delimited OCR equations remain follow-up work. See
[the learning quality benchmark](docs/ACCURACY_BENCHMARK.md) for the metrics and
held-out evaluation protocol.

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
    H --> I
~~~

### Existing service boundaries

- **FastAPI:** authentication, upload, translation, educational summaries, document Q&A, transcript-backed video summaries/Q&A, speech APIs, uploaded-video dubbing and the browser live-translation WebSocket.
- **PostgreSQL / SQLAlchemy / Alembic:** users, documents, processing jobs, translations and uploaded-video dubbing projects.
- **Redis / ARQ:** background OCR for Google Vision, Bodhan and Sarvam Vision, uploaded-video dubbing jobs, worker heartbeat and request rate limiting.
- **Private storage:** source uploads and generated video/audio exports, using the configured local or S3-compatible backend.
- **OCR and document understanding:** Sarvam Vision Document AI Parse, Google Cloud Vision and optional Bodhan IndicOCR, subject to configured language/task capabilities. Optional Pix2Text adds local layout and formula detection; selected crops are inspected by GLM-5.3 Flash.
- **Language providers:** Sarvam for translation, chat, speech and dubbing; configured Gemini/SraVaani speech integrations where applicable.
- **Next.js:** the student dashboard, upload intake, Study Workspace, material history, language settings and extension-token management.
- **Chrome Manifest V3 extension:** user-initiated tab audio capture, offscreen audio processing, WebSocket transport and translated speech playback.

See [Architecture and current implementation status](docs/ARCHITECTURE_AND_STATUS.md), [Student learning implementation plan](docs/STUDENT_LEARNING_IMPLEMENTATION_PLAN.md), [Browser live-translation architecture](docs/BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md), [Accuracy benchmark](docs/ACCURACY_BENCHMARK.md) and the [Production-readiness runbook](docs/PRODUCTION_READINESS.md).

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

The worker is required for queued OCR and uploaded-video dubbing jobs. The API health endpoints are `/health` (liveness) and `/ready` (aggregate readiness). Interactive API documentation is disabled by default. Enable it locally with `API_DOCS_ENABLED=true`; staging and production reject that setting.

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

- Uploaded documents and generated exports are stored in the configured private storage backend. OCR uploads are queued; a running ARQ worker is required for processing.
- Cloud OCR, translation, speech recognition, TTS and dubbing may incur provider charges. The UI requests consent for metered processing paths.
- The Chrome extension sends captured tab audio to the configured BharatVoice backend and its speech/translation providers after the user starts a session and accepts the explicit consent. With that consent, finalized transcript text and translated text are saved in the user's private Video Learning library; raw tab audio/video are not stored.
- YouTube live voice-over uses Chrome tab capture, not a YouTube API or video download. Playback is **segment-based**, not word-synchronized; translation or TTS can lag behind the video, and media-clock synchronization and drift correction are not yet implemented.
- Some sites, DRM-protected streams and browser policies may prevent tab audio capture. Real-browser/site compatibility must be tested.
- Live extension transcripts can be saved, summarized and queried with captured-audio offset citations. Cross-session transcript search and exact seek-to-citation remain planned; captured-audio offsets are not exact video media-clock positions.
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
2. Evaluate educational summaries and formula extraction against verified, multi-language ground truth; add proper equation rendering and math-to-speech.
3. Improve learning Q&A beyond the BM25 baseline with held-out retrieval tests, hybrid/dense retrieval, reranking and transparent claim verification.
4. Improve live voice-over latency, provider reconnects and shutdown behavior, then align transcript offsets to the video media clock.
5. Test production migrations, queue recovery, worker health, storage lifecycle, provider quotas and operational alerts.
6. Add external search with explicit source separation and citations.

The guiding rule is simple: **one student workspace, one shared learning assistant, and reusable document/video processing services.** New capabilities should extend these paths rather than create disconnected mini-products.
