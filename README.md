# BharatVoice

**A multilingual study workspace for notes, documents and video lessons.**

BharatVoice helps students turn class notes, scanned pages and PDFs into material they can understand and revise in their preferred language. The product is centered on one learning workflow: upload a source, review what was extracted, generate structured study notes, ask questions grounded in the material, and translate content without losing the original context.

The BharatVoice Live Chrome extension adds an experimental, segment-based translated voice-over for YouTube lectures and other supported video tabs. It captures tab audio while a video plays and plays translated speech through the browser speakers; no video upload is required. Uploaded-video dubbing is also available as a separate asynchronous workflow. See the [Chrome extension guide](extension/chrome/README.md) for installation and use.

## Student workflows

| Workflow | Current status | What it does |
|---|---|---|
| Notes and image intake | Free local implementation | Upload PDFs, PNG, JPG/JPEG, WebP, BMP, GIF and TIFF images to private storage and enqueue OCR in Redis/ARQ. Searchable PDF text layers are preserved; scanned pages use local Tesseract with installed language packs, reading-order lines, bounding boxes and confidence metadata. No hosted OCR API is called. |
| Structured study summaries | Free offline extractive implementation | Quick, detailed and exam-oriented revision notes rank and select verbatim source spans, retain page references and reject any excerpt that is not present in the source OCR. They stay in the source language; no hosted LLM or translation API is called. |
| Document Q&A | Implemented prototype | Multi-document BM25 retrieval, page references, answer citations and a separate claim-verification pass. |
| Concept explanation | Partial | The learning assistant can explain retrieved concepts and formula steps when the selected material supports them. |
| Document translation | Implemented | Translate extracted text into a supported language and retain a link to the source document. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Submit a lecture video to the configured dubbing provider and retrieve a dubbed MP4; subtitle export is optional. |
| YouTube live video voice-over | Experimental | Capture active YouTube or other supported tab audio after a user action, transcribe speech, save finalized transcript segments with audio-relative offsets after explicit consent, translate finalized segments and play synthesized speech while the video continues. |
| Video summaries and transcript-grounded Q&A | Implemented prototype | Summarize saved live-video transcripts and answer questions with model-verified citations to captured-audio offsets. Offsets are not synchronized to the video media clock. |
| External search integration | Planned | Supplement document-grounded answers with clearly separated, cited external sources. |
| Low-confidence OCR review | Implemented prototype | Original OCR remains unchanged. Low-confidence lines are stored with page, region, confidence and human-review status. An optional locally installed TrOCR model can produce an English transcription candidate; it is clearly unverified and is never treated as ground truth. No hosted vision model is called. |

**Image intake:** raster uploads are normalized to bounded, orientation-correct image pages before provider processing. PNG, JPEG, WebP, BMP, GIF and TIFF are accepted; multi-page TIFF pages are preserved, while GIF uses its first frame. SVG and other vector formats are intentionally not accepted as untrusted active content.

**Accuracy note:** passing software tests does not establish OCR, summary, translation or answer quality. Visual formula and figure interpretations are candidates that remain unverified until checked against the source page. The evaluation targets in [the learning quality benchmark](docs/ACCURACY_BENCHMARK.md) are proposed acceptance criteria, not measured product scores. The current Q&A retriever is BM25 lexical retrieval; it is not dense, hybrid or multimodal RAG.

### Free local OCR and evidence-first study notes

The document OCR and educational-summary endpoints run without hosted OCR,
vision, LLM or translation APIs. The upload screen has no provider selector or
cloud-cost consent because these two workflows do not send the document to a
paid service.

1. **Searchable PDF:** retain the embedded PDF text layer and its line geometry
   whenever it contains a usable amount of text.
2. **Scanned PDF and raster image:** normalize raster formats into page images,
   render PDF pages locally at 300 DPI, and run Tesseract with the installed
   language data. Store line text, reading order, bounding boxes, confidence,
   extraction method and source page in the structured OCR record.
3. **Review uncertain text:** a Tesseract confidence below the configured
   threshold marks a region for human review. That score is a recognizer signal,
   not a calibrated probability that the text is correct. The original OCR text
   is preserved.
4. **Optional local handwriting candidate:** TrOCR can be enabled only when its
   model files are already mounted on the backend and local-only loading works.
   The current adapter attempts English low-confidence lines only. Its
   transcription is a separate unverified candidate; it never replaces OCR.
   No automatic model download or external inference request is made.
5. **Source-grounded summaries:** quick, detailed and exam styles rank source
   sentences and select verbatim excerpts. The summary engine checks every
   factual bullet against the normalized source text and keeps the page marker.
   It does not invent explanations, worked solutions or concept-map edges.

The offline summary remains in the document's source language. A requested
different response language is not translated in this free mode; the API reports
translation_applied=false instead of silently invoking a paid translation route.
When source OCR is weak, the summary can only select weak text; human review of
the original scan remains necessary.

**Known accuracy limits:** Tesseract is a practical open-source baseline for
printed text, not a reliable general cursive-handwriting recognizer. The optional
TrOCR route is candidate generation for English only and still needs a human-
reviewed evaluation corpus. This implementation does not claim exact LaTeX,
matrix-cell, table or diagram recognition. OCR confidence is not a substitute
for character/word error rate (CER/WER) on a held-out, human-transcribed dataset.

### Local OCR setup

The backend Docker images install Tesseract and the language packs currently
supported by the local OCR registry. For a local non-Docker backend, install the
matching Tesseract binary and language data in the operating system, then install
the backend dependencies:

```bash
cd backend
python -m pip install -e ".[dev]"
tesseract --list-langs
```

Optional local English handwriting candidates require a model folder placed on
the backend host ahead of time. Install the optional dependencies and set:

```bash
python -m pip install -e ".[handwriting-ocr]"
HANDWRITING_OCR_ENABLED=true
HANDWRITING_OCR_MODEL_PATH=/models/trocr-handwritten
```

The model path must contain already-downloaded model files. The runtime loads it
with local-only flags and does not fetch weights. This option is disabled by
default because TrOCR weights can consume substantial memory and CPU.

For Docker deployments, build the API and worker images with the optional runtime
dependency enabled, then mount the model directory at the configured path:

```bash
docker build -f backend/Dockerfile --build-arg INSTALL_HANDWRITING_OCR=true -t bharatvoice-api .
docker build -f backend/worker.Dockerfile --build-arg INSTALL_HANDWRITING_OCR=true -t bharatvoice-worker .
```

Set HANDWRITING_OCR_ENABLED=true and HANDWRITING_OCR_MODEL_PATH to the mounted
directory. The default build remains lighter and does not install PyTorch.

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
- **Redis / ARQ:** background local Tesseract OCR, uploaded-video dubbing jobs, worker heartbeat and request rate limiting.
- **Private storage:** source uploads and generated video/audio exports, using the configured local or S3-compatible backend.
- **OCR and document understanding:** local Tesseract OCR plus local PDF text extraction. Optional TrOCR candidates are generated only from a pre-provisioned local model directory. The summary engine is extractive and source-span-checked; no paid model is used in document OCR or study summaries.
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
- No API key is required for local OCR or offline study summaries. API credentials are still needed only for separate hosted features such as translation, speech and video dubbing.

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
