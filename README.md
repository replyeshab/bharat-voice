# BharatVoice

**A multilingual newspaper reader that turns PDF uploads into clear, accessible news.**

BharatVoice is being refocused around a simple reader journey: upload a newspaper PDF, extract its stories, generate a clean source-grounded summary, translate the content into Indian languages, listen to it, and ask questions with references to the original pages. The primary experience is newspaper summarisation; translation, voice accessibility and the chatbot support that experience.

The existing OCR, document storage, language registry, Indic translation, speech recognition, text-to-speech and document-grounded Q&A services are being reused rather than replaced. The current restoration branch updates the product experience and wires read-aloud and microphone controls into the existing speech APIs. Newspaper-specific article segmentation, advertisement classification/separation and a dedicated editorial summarisation pipeline remain follow-up implementation work; they should not be considered shipped until their extraction and quality checks are in place.

The previous live-video translation and uploaded-video dubbing capabilities remain in the codebase but are no longer part of the primary newspaper-reader journey. See the [Chrome extension guide](extension/chrome/README.md) for the separate experimental video workflow.

## Current document and accessibility capabilities

| Workflow | Current status | What it does |
|---|---|---|
| Notes and image intake | Integrated; model-provisioning gated | PDF and raster-image uploads are stored privately and queued through Redis/ARQ. Searchable text, scanned pages, layout blocks, reading order, formulas, tables and chart/image blocks are parsed by local PaddleOCR-VL 1.8 / PP-DocLayoutV4. Local Qwen2.5-VL handles selected diagram/figure interpretation and separate handwriting/formula transcription candidates. No hosted OCR or vision inference fallback is used. |
| Structured study summaries | Integrated; model-provisioning gated | Extractive revision notes preserve verbatim source spans and page citations. A locally provisioned GGUF tutor generates conceptual explanations, with a separate citation-verification pass; IndicTrans2 provides offline Indic translation. |
| Document Q&A | Implemented prototype | Multi-document BM25 retrieval, page references, answer citations and a separate claim-verification pass. |
| Concept and derivation explanation | Integrated prototype; evaluation required | The local tutor explains concepts, visible symbols and source-supported derivation transitions. Formula OCR evidence is attached separately only when it matches the primary OCR transcript; uncertain symbols/steps must be flagged for source review. |
| Document translation | Implemented | Translate extracted text into a supported language and retain a link to the source document. |
| Uploaded-video dubbing | Implemented asynchronous workflow | Submit a lecture video to the configured dubbing provider and retrieve a dubbed MP4; subtitle export is optional. |
| YouTube live video voice-over | Experimental | Capture active YouTube or other supported tab audio after a user action, transcribe speech, save finalized transcript segments with audio-relative offsets after explicit consent, translate finalized segments and play synthesized speech while the video continues. |
| Video summaries and transcript-grounded Q&A | Implemented prototype | Summarize saved live-video transcripts and answer questions with model-verified citations to captured-audio offsets. Offsets are not synchronized to the video media clock. |
| External search integration | Planned | Supplement document-grounded answers with clearly separated, cited external sources. |
| Handwriting, formula and visual review | Integrated experimental; evaluation required | PaddleOCR-VL is the primary parser. Qwen2.5-VL produces separate unverified original-script handwriting candidates, LaTeX candidates and diagram/chart descriptions for selected regions. These candidates never overwrite verbatim OCR and require source-page review. |

**Image intake:** raster uploads are normalized to bounded, orientation-correct image pages before provider processing. PNG, JPEG, WebP, BMP, GIF and TIFF are accepted; multi-page TIFF pages are preserved, while GIF uses its first frame. SVG and other vector formats are intentionally not accepted as untrusted active content.

**Accuracy note:** passing software tests does not establish OCR, summary, translation or answer quality. Visual formula and figure interpretations are candidates that remain unverified until checked against the source page. The evaluation targets in [the learning quality benchmark](docs/ACCURACY_BENCHMARK.md) are proposed acceptance criteria, not measured product scores. The current Q&A retriever is BM25 lexical retrieval; it is not dense, hybrid or multimodal RAG.

### Offline multimodal document intelligence

The production document path is a required local model pipeline, not a Tesseract-only success path and not an optional paid-provider fallback.

1. **Intake and storage:** authenticated PDF/image uploads are validated, written to private Backblaze B2 storage and queued through Redis/ARQ. Upload requests cannot select a hosted OCR provider.
2. **Page parsing:** local PaddleOCR-VL 1.8 with PP-DocLayoutV4 extracts page layout, reading order, multilingual text, formulas, tables, chart content and image-block text. Searchable PDF text is retained where applicable; scanned pages are rendered locally.
3. **Region routing:** diagram, chart and figure regions are routed to local Qwen2.5-VL for visual descriptions. Formula regions receive a separate LaTeX transcription candidate. Explicit handwriting-labelled and low-confidence text regions receive original-script transcription candidates; a separate page-level Qwen screen helps catch neat/high-confidence handwriting that layout labels may miss.
4. **Evidence separation:** primary OCR text is immutable source transcription. Qwen and other recognizer outputs are stored separately as unverified candidates with page/region provenance. A candidate is never silently substituted for source OCR.
5. **Learning:** extractive revision notes retain verbatim source spans and page references. The local GGUF tutor produces conceptual explanations and numbered derivation walkthroughs only from supplied evidence. Verbatim Paddle formula text is included as separate evidence only when it matches the primary OCR transcript. A second-pass verifier checks citations; this reduces unsupported claims but is not a proof of correctness.
6. **Translation:** IndicTrans2 runs locally for supported language pairs. If a required model fails, the API reports an explicit error rather than silently calling a paid inference service or pretending translation succeeded.

**Model provisioning is a hard deployment gate.** Every production OCR worker requires four private B2 archives: `document_parser` (PaddleOCR-VL layout + recognizer), `local_vision` (Qwen2.5-VL snapshot), `local_llm` (one GGUF tutor), and `indictrans2` (the three IndicTrans2 model families). Configure `LOCAL_MODEL_ARTIFACTS_JSON` with private object keys and real SHA-256 hashes. The worker validates and stages the bundles before becoming ready. Model weights and secrets must never be committed to Git.

The documented local-vision resource floor is **32 GB container RAM for CPU inference or 16 GB GPU memory**. These are startup thresholds, not performance guarantees. A small Render instance that does not meet them cannot run this required backbone; do not bypass readiness checks to force it online. A separate adequately provisioned worker is preferable to sharing a small API instance with model inference.

**Accuracy boundary:** handwriting, formula transcription, chart values and diagram relationships remain experimental until measured on a held-out, human-transcribed corpus for each language and document type. Preserve original page images and show review status. Measure CER/WER, formula exact-match/edit distance, table structure, diagram-label/relationship accuracy, coverage, latency and peak memory before claiming production-grade accuracy. No OCR model guarantees perfect recognition.

See [required local model provisioning](docs/LOCAL_MODEL_PROVISIONING.md), [architecture and implementation status](docs/ARCHITECTURE_AND_STATUS.md), [accuracy benchmark](docs/ACCURACY_BENCHMARK.md) and [production-readiness runbook](docs/PRODUCTION_READINESS.md).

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

- **FastAPI:** authentication, upload, OCR status/retry, educational summaries, document Q&A, transcript-backed video learning, speech APIs and dubbing orchestration.
- **PostgreSQL / SQLAlchemy / Alembic:** users, documents, processing jobs, translations and video-dubbing projects.
- **Redis / ARQ:** queued document parsing, bounded retries, video-dubbing jobs and worker heartbeat.
- **Private storage:** source uploads, model archives and generated media use the configured private S3-compatible Backblaze B2 backend.
- **Document parser:** PaddleOCR-VL 1.8 / PP-DocLayoutV4 runs locally for layout-aware page parsing. Qwen2.5-VL is a separate local visual/handwriting/formula candidate engine. The four model bundles are mandatory for production worker readiness.
- **Learning pipeline:** verbatim source-grounded extractive notes, local GGUF conceptual explanations, citation verification and local IndicTrans2 translation. Formula OCR candidates remain separate from primary source text.
- **Next.js:** student dashboard, upload intake, Study Workspace, material history, review states and language settings.
- **Chrome Manifest V3 extension:** user-initiated tab audio capture, offscreen audio processing, WebSocket transport and translated speech playback. This remains a separate experimental video workflow.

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
python -m pip install -e ".[dev,document-parser,local-translation,local-learning,local-vision]"
~~~

Configure PostgreSQL, Redis, private Backblaze B2 storage, authentication secrets and allowed frontend origins/hosts. The default high-capability parser uses PaddleOCR-VL, Qwen2.5-VL, local GGUF and IndicTrans2 bundles; it is intended for a separately provisioned worker with substantial RAM (the vision CPU path is configured for a 32 GB minimum), not a small free web instance.

For low-memory CPU hosting, set `DOCUMENT_OCR_ENGINE=tesseract`. This uses native PDF text/table extraction, local Tesseract OCR for scanned pages, and image/vector region detection without loading PyTorch, PaddleOCR, Qwen, IndicTrans2 or GGUF models. It is deliberately honest about limitations: handwriting and complex formula/diagram interpretation are not inferred in this profile. Tune `OCR_MAX_PAGES` and `OCR_RENDER_DPI` to constrain memory. The repository's `render.yaml` provides a Render Free blueprint with a 5-page, 160-DPI OCR limit and a 5 MB upload limit. It expects externally provisioned PostgreSQL, Redis and private S3-compatible storage; Render's ephemeral filesystem is not used for user uploads.

The lightweight profile supports OCR, native PDF text/tables, source-grounded extractive summaries and lexical BM25 retrieval. Local-model-dependent translation and conceptual Q&A require the heavyweight model profile or separately configured providers. Settings are defined in `backend/app/core/config.py`.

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
