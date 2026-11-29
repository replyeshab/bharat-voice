# Bharat Voice — architecture notes

## System shape

```text
Browser (Next.js)
  ├── HttpOnly session cookie
  ├── responsive editorial reader / scan / voice UI
  └── FastAPI JSON + multipart API
       ├── PostgreSQL (users, documents, jobs, translations and processing state)
       ├── Redis (rate limits + ARQ queue)
       ├── private storage (local dev volume or S3-compatible object store)
       ├── OCR worker (PyMuPDF + Pillow + Tesseract)
       └── BHASHINI inference adapter (server-side API key)
```

## Processing lifecycle

1. The browser sends a PDF or raster image and an explicit source-language choice.
2. The API validates extension, declared MIME type, byte signature and maximum size; it creates a private storage object and a database document/job row.
3. The API enqueues an ARQ worker job in Redis and returns `202 Accepted`.
4. The worker reads the private object, runs the configured Tesseract language pack, stores extracted text and optionally requests BHASHINI text-language detection.
5. The reader polls the document state, lets the user review/correct OCR, and calls the BHASHINI translation endpoint only when configured. Translation records are persisted with source/target language, provider, text and optional document link.
6. Summarisation currently uses a transparent extractive method (leading sentences). It does not generate unseen facts.
7. Browser speech recognition and speech synthesis are used only when supported by the browser/device. They are not represented as a universal language capability.

## Trust boundaries

- Uploaded bytes and OCR text are untrusted. Files are not served from a public static directory.
- Provider credentials stay in backend environment variables and never enter the Next.js client bundle.
- API mutations check allowed Origin values when a browser Origin is present. Session cookies are HttpOnly and SameSite=Lax; production enables Secure.
- The frontend does not persist session tokens in localStorage/sessionStorage.
- User-owned document queries always scope by authenticated user ID. Deletion removes object storage content and cascades document/job records.
- Redis backs API rate limiting and the async queue. In production, the API fails closed when Redis rate limiting is unavailable.

## Reliability choices and current limits

- OCR is performed in an ARQ worker, not on the upload request path. The API accepts an optional `Idempotency-Key`; the frontend keeps it stable for retries of one selected file, and the database enforces uniqueness per user. ARQ also receives a stable per-document OCR job ID.
- The worker uses a stable ARQ job ID and retries eligible transient storage/system failures for up to two attempts; max job runtime is five minutes. Documents and jobs expose queued/processing/completed/failed states.
- BHASHINI calls use explicit timeouts and validate response shape. Translation currently runs in the API request with a 45-second client timeout (not a background job yet); provider errors surface to the user rather than returning fabricated text.
- OCR is restricted to language packs installed in the worker image. The API registry reports actual Tesseract language data available at runtime.
- No live news ingestion, scraping, editorial verification or publisher licensing workflow is included in this milestone. The dashboard's sample cards are explicitly labelled as illustrative and are not news.
- No account recovery, MFA, refresh-token rotation, admin panel, OCR crop-box storage, or full observability stack is included yet. These are deployment-hardening milestones.

## Scaling path

- Split OCR, translation, summarisation and speech jobs into separate ARQ queues/workers with per-provider concurrency budgets.
- Use S3-compatible storage with private buckets, lifecycle rules, server-side encryption, KMS-managed keys and short-lived signed URLs if document downloads are added.
- Add translation idempotency keys and a transactional outbox for reliable DB-to-queue dispatch.
- Add job heartbeats, dead-letter handling, Prometheus/OpenTelemetry metrics, structured traces and provider-level circuit breakers.
- Put Next.js and FastAPI behind one HTTPS origin/reverse proxy to simplify secure cookies and CSP.
