# BharatVoice production-readiness checklist

This checklist separates merged application code from the runtime, security and quality work an operator must complete. A green CI run is necessary, but it does not certify OCR accuracy, model quality, provider availability or production deployment.

## 1. Runtime topology

Run these as separate services:

- **Next.js frontend** — same-origin API proxy to the FastAPI service.
- **FastAPI API** — authenticated routes, upload orchestration, summaries, Q&A, translation and live WebSocket.
- **ARQ worker** — required for document OCR and uploaded-video dubbing. The Docker entrypoint runs it beside FastAPI by default (`RUN_ARQ_WORKER=true`) for a single Render web service. Set `RUN_ARQ_WORKER=false` on the API only when a separate worker service is deployed.
- **PostgreSQL** — persistent user, document, job, transcript and video-dubbing state.
- **Redis** — ARQ queue, request rate limiting and worker heartbeat.
- **File storage** — local storage is supported for demos and temporary deployments. Render's free filesystem is ephemeral, so uploaded files can disappear after restarts, redeploys or spin-down. Use private S3-compatible storage for durable production uploads.

The upload API stores the source privately and enqueues OCR. It does not wait for the OCR provider. A running ARQ worker is therefore a hard dependency for document extraction.

## 2. Required deployment configuration

Use the exact environment variable names defined in backend/app/core/config.py and backend/.env.example. At minimum, production must supply:

- APP_ENV=production and API_DOCS_ENABLED=false.
- A unique SECRET_KEY of at least 32 characters.
- CORS_ORIGINS and ALLOWED_HOSTS restricted to the deployed frontend/API domains.
- DATABASE_URL for PostgreSQL and REDIS_URL for a private Redis instance.
- STORAGE_BACKEND=local for temporary/demo deployments (no S3 variables required). On Render Free, this is ephemeral and uploaded files are not durable. For durable user uploads, choose STORAGE_BACKEND=s3 with a private bucket and credentials; set the endpoint for S3-compatible providers that require one.
- No API key is required for document OCR or educational study summaries: both run locally. SARVAM_API_KEY is still used only by separate hosted features such as document translation, live speech and video dubbing.
- Google Vision and Bodhan OCR keys are not used by the document upload or retry paths in this branch.
- Email credentials and a verified sender when password-reset email is enabled.

Model bundles are loaded per capability, not during ARQ startup. Provision the `document_parser` bundle before accepting PDF/image OCR jobs. Provision `local_vision`, `local_llm` and `indictrans2` only for the specialist features being enabled. Missing vision weights must leave regions in human-review state; missing tutor/translation weights must return a capability-specific unavailable response. Do not install or load large vision weights on a small hosted worker without measuring startup time and memory use. See `docs/CAPABILITY_BASED_DOCUMENT_PIPELINE.md`.

Provider keys must stay on the backend. Never add them to Next.js public variables, browser extension code or client bundles.

## 3. Database and worker rollout

Before deploying this release:

1. Take a database backup and verify that it can be restored.
2. Run alembic upgrade head against the production database. This release adds the selected OCR provider column, user-owned video transcript session/segment tables, sampled player-clock offsets and the separate visual-consent flag on video sessions.
3. Deploy the API and ARQ worker from the same repository revision. With the Dockerfile's default entrypoint, Render runs both processes together; set `RUN_ARQ_WORKER=false` only when a separate ARQ worker is deployed.
4. Confirm the API and worker connect to the same private Redis and PostgreSQL services.
5. Verify GET /health returns the generic liveness response and GET /ready returns only an aggregate HTTP 200/503 status. Run `python -m app.ops.production_preflight` from a controlled operator environment for database, migration, Redis and worker diagnostics; do not publish that report.
6. Confirm `/docs`, `/redoc` and `/openapi.json` are unavailable outside development.
7. Upload a searchable PDF and a scanned/image document. Verify the local PaddleOCR-VL parser produces page/region structure, preserves reading order and original OCR evidence, and flags uncertain regions. Confirm that the worker can start without optional specialist bundles; then verify Qwen visual candidates appear only when the local_vision bundle is available. Missing vision weights must not fabricate descriptions or discard usable OCR. A missing document_parser bundle must fail the OCR job clearly rather than mark it complete.
8. Start a short live-translation session with test audio consent; verify source/translated transcript segments appear in the private Video Learning library and can be deleted.

GET /health is a process liveness probe. GET /ready is an aggregate readiness probe and intentionally returns HTTP 503 when PostgreSQL, Redis or the ARQ worker heartbeat is missing. Its public body never identifies the failing dependency. Detailed checks belong in the operator-only production preflight.

## 4. Operational safeguards

- Document OCR and study summaries run locally and do not require cloud-provider consent. Keep uploaded-video dubbing behind explicit cost consent; sampled video-frame analysis has its own separate, persisted consent flag. Other metered services continue to require their applicable consent.
- Keep raw video/tab audio and sampled frame image bytes out of transcript persistence. The live transcript store saves finalized speech text, translated text, audio offsets, optional player-clock estimates and text-only vision observations. Record the separate visual-consent flag on the session.
- Preserve document/session ownership checks on every read, summary, Q&A, export and delete API.
- Keep worker retries conservative for billable provider calls. Do not automatically resubmit a provider job when its billable status is unknown.
- Alert on /ready failures, queue growth, OCR failure rate, provider 401/403/429/5xx responses, storage errors, worker restarts and video-dubbing jobs that remain active beyond expected service limits.
- Monitor provider spend by endpoint and user. Apply account-level quotas and abuse controls before inviting large numbers of users.
- Configure database backups, object lifecycle policies, storage encryption, retention/deletion policy and incident response contacts.
- Keep request logs free of auth tokens, transcript content, document OCR text and private object URLs. Use correlation IDs for tracing across API and worker logs.
- Test restore and deletion behavior, including cascade deletion of video transcript sessions and segments.

## 5. AI quality gates that are still required

The repository includes a benchmark protocol, but no production OCR or learning-quality score is claimed until these tests are run on held-out, human-reviewed material.

- OCR: CER/WER for each supported language, scan quality, columns, handwriting, tables and multi-page PDFs. The executable scorer is `backend/app/evaluation/document_quality.py`.
- Mathematics: symbol-sensitive formula exact match, normalized edit distance, matrix dimension/entry accuracy and region IoU. These metrics are implemented in the document-quality evaluator, but still require source-reviewed labels.
- Visual understanding: label recall, relationship accuracy, unsupported-detail rate and human-review recall. Evaluate frame sampling coverage separately from VLM interpretation accuracy.
- Summaries: key-concept coverage, factual consistency, formula/number preservation, important omission rate and unsupported-claim rate.
- Document/video Q&A: Recall@5, MRR@5, NDCG@5, citation precision and unsupported-claim rate. Include separate slices for OCR text, unverified visual observations and mixed evidence.
- Translation and speech: native-speaker adequacy/pronunciation reviews by language, technical terminology preservation and noise/accent evaluation.
- Live video: real-Chrome audio and video-track compatibility, pause/seek/rate-change behavior, reconnects, sample cadence/caps, frame coverage, segment loss, audio latency and drift. Optional sampled video-time estimates and separately consented frame observations are implemented on the feature branch, but are not frame-accurate and need real-browser validation.

Every reported quality result must include dataset version, held-out sample count, language, provider/model version, configuration, prompt version, run date and denominators.

## 6. Known product gaps — do not label as production-ready yet

- Ranked retrieval now includes BM25 plus optional dense embeddings, reciprocal-rank fusion and cross-encoder reranking. Model paths are disabled by default and must be benchmarked against BM25 on human-labelled per-language data before enablement.
- Formula, handwriting and figure interpretations remain candidates with explicit review status. Cached visual observations can now participate in document Q&A and study summaries can emit a source-bounded concept map. These model outputs are not verified source truth. KaTeX equation rendering and notation-aware formula read-aloud are implemented; handwriting accuracy, broader LaTeX coverage, accessibility/visual QA and native-speaker technical pronunciation review remain unmeasured.
- Pix2Text is optional and disabled by default; provider credentials, host resources and local model installation must be validated.
- Live voice-over remains segment-based. Seek-epoch-aware player-clock estimates flow into transcript, summary and Q&A provenance, but they are not frame-accurate; synchronized voice scheduling, drift correction and click-to-seek citations are not implemented.
- Cross-session video transcript search and external web search are not implemented. The live extension feature branch can optionally analyse up to 60 cropped samples of the visible video-player region per session, saving bounded text observations and approximate video times only; surrounding tab content is discarded client-side. This is not full-video visual understanding, frame-accurate captioning or exact handwriting OCR. DOCX/PPTX extraction recovers common Word OMML formula candidates, accessible image descriptions, related PPTX chart/SmartArt text and speaker notes where present. Embedded Office image OCR, OLE equations, diagram relationships and complex layout still need specialized extraction/evaluation.
- Executable offline scorers now cover document OCR/math/layout, Office text extraction, retrieval parameters and video-clock timing. No real-world OCR, summary, translation, retrieval, Office or video-Q&A benchmark has yet been measured because no human-reviewed corpus is present in the repository.

**Release rule:** call the application production-ready only after the operational checks in sections 1–4 and the agreed quality gates in section 5 pass in the actual deployment environment. Do not treat merged source code or passing unit tests as a substitute for those checks.


## 7. Feature-branch implementation status (14 December 2026)

This section describes code added on `feat/free-local-ocr-grounded-summaries`; it is not a claim that the branch has passed CI, been deployed or been merged.

- **Implemented on this branch:** local Tesseract OCR for searchable/scanned PDFs and raster images; page/line confidence and bounding-box metadata; low-confidence review regions; optional locally provisioned English TrOCR candidates kept separate from original OCR; offline extractive summaries with source-span verification and page references; removal of OCR provider selection and paid OCR consent from document upload; existing hosted visual-model calls are not used by the summary endpoint.
- **Still experimental:** handwriting OCR, formula/diagram interpretation, concept-map relationship quality and Chrome video-track capture/frame sampling. These need human-reviewed datasets, provider smoke tests and real-browser validation.
- **Not implemented or not verified:** measured real-world handwriting/visual accuracy, automatic correction of OCR, frame-accurate captioning, synchronized voice scheduling/drift correction, click-to-seek citations, external web search and cross-session semantic video/document search. Dense/reranker runtime enablement and provider voice quality also require deployed-host verification.

Do not call candidate handwriting or LaTeX transcriptions ground truth. Do not call sampled frame timestamps frame-accurate. Do not publish quality percentages until the benchmark record contains dataset version, held-out counts, model/provider version, run date and denominators.

### Pull requests

PRs #37, #36, #34, #33, #26, #24 and #5 are confirmed merged. PR #38 (local DOCX/PPTX extraction) is merged; backend and frontend CI passed. PR #4 is an unrelated Vercel Analytics revert and remains open; it is not a blocker for the AI capability work and should be handled separately.


## 8. Executable release tools (13 December 2026)

- `backend/app/evaluation/retrieval_tuning.py`: one-factor parameter sweeps, explicit train/dev/test selection, per-language ranking metrics; optional dense/reranker model paths require an explicit flag.
- `backend/app/evaluation/document_quality.py`: CER/WER, whitespace-only LaTeX comparison, matrix dimensions/entries and region IoU metrics.
- `backend/app/evaluation/office_quality.py`: DOCX/PPTX extraction scoring against human-reviewed references.
- `backend/app/evaluation/video_clock_metrics.py`: timestamp coverage, absolute error and signed bias per browser scenario.
- `backend/app/ops/production_preflight.py`: production configuration, database, migration, Redis, ARQ worker heartbeat and optional put/get/delete checks against the selected storage backend.

Run commands and dataset schemas are in [QUALITY_EVALUATION_RUNBOOK.md](QUALITY_EVALUATION_RUNBOOK.md). Browser scenarios are in [VIDEO_CLOCK_VALIDATION.md](VIDEO_CLOCK_VALIDATION.md).

**Not yet run:** these evaluators need a real, consented corpus with human-reviewed references. The repo currently contains no such benchmark dataset. The production preflight also cannot be reported as passed until it is run with the actual deployment environment and infrastructure.


## 9. API, Redis and database hardening

- Production/staging startup rejects local/default PostgreSQL and Redis URLs, unauthenticated data-service URLs and API-doc opt-in; it requires a unique secret key. Local file storage is permitted as a temporary deployment choice, but it is ephemeral on Render Free and is not suitable for durable user uploads. Use private S3-compatible storage before relying on persistent user documents. Development may continue to use local services.
- Swagger, ReDoc and the OpenAPI endpoint are disabled by default; they require explicit `API_DOCS_ENABLED=true` in development and production rejects that setting. Keep interactive documentation local or behind a separately authenticated internal documentation environment.
- Redis connections have an explicit per-process cap, socket timeouts and connection health checks. The rate-limit counter increment and first expiry are performed atomically.
- Rate-limit keys are HMAC-derived; raw client IP addresses and request paths are not stored in Redis key names.
- PostgreSQL API connections use a bounded pool, connection/command timeouts, statement timeout and idle-transaction timeout. Keep the total pool budget across API replicas and workers below the provider's connection limit.
- Restrict database and Redis networking to the services that need access. Use authenticated private endpoints, TLS where required by the provider/network, least-privilege database credentials and tested backups.
- User-visible background-job errors use stable safe messages rather than raw provider/database/Redis exception text.
- The public readiness probe is intentionally non-diagnostic. Run the production preflight command from a protected operator environment to inspect component-level status. Redis ACLs must permit the ARQ queue commands and the atomic Lua `EVAL` script used for rate limiting.
