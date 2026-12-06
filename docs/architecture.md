# Bharat Voice architecture

## System shape

```text
Browser (Next.js / React)
  ├── HttpOnly session cookie
  ├── responsive scan, reader, language and voice workspaces
  └── same-origin API proxy to FastAPI
       ├── PostgreSQL (users, documents, jobs, translations and processing state)
       ├── private local or S3-compatible document storage
       ├── Google Cloud Vision or optional Bodhan IndicOCR
       ├── Sarvam Translate, Saaras, Bulbul and chat completions
       └── optional Bodhan Indic-Speak fallback

ARQ worker code is present, but the current upload endpoint runs OCR synchronously.
```

## Document lifecycle

1. The browser uploads one supported file, or submits a batch of up to five PDFs as separate document requests. Each file is limited to 15 MB; PDF OCR is limited to 30 pages per file.
2. The API validates the extension, declared MIME type, byte signature, page limit, source-language support and explicit cloud-processing consent.
3. The API stores the original bytes privately and creates a document and OCR job record.
4. For the hosted demo, the request handler reads the stored file and calls Google Vision or Bodhan OCR inline. A successful result is saved as page-aware OCR text; errors are stored on the document and job.
5. The Reader loads the authenticated OCR result, lets the user review and edit the source text, then offers translation, story extraction and summaries.

The repository also has an ARQ worker implementation, but the current upload route does not enqueue it. Moving OCR to the worker is a deployment-hardening task before larger documents or higher traffic.

## Newspaper Q&A and evidence handling

- Users can select up to five completed uploads and choose an inclusive page range for each. The API rechecks ownership, readiness and page bounds before retrieval.
- OCR is split into paragraph chunks with page metadata. BM25 ranks passages across all selected documents so scores can be compared within the same search.
- A second retrieval pass adds rare terms from the strongest first-pass passages. Those bridge terms help follow-up questions and cross-document comparisons find passages that use related names, places, dates or projects.
- When source languages differ from the question language, the API can add Sarvam translations of the question as retrieval hints. Translated queries are not treated as answer evidence.
- The answer model receives only retrieved excerpts, conversation context and source labels. It is told to ignore instructions inside OCR text, preserve attribution and cite every factual sentence.
- The API removes citations that do not refer to retrieved passages. A second model pass checks each answer sentence against the passages cited in that sentence. Unsupported sentences are dropped; if no sentence survives, BharatVoice returns a localized abstention.
- Returned citations include the document name and OCR page. They locate the source text but do not certify the OCR or newspaper reporting as independently true.

Retrieval is two-pass lexical BM25 with term expansion, not embedding-based semantic search. It works best when the source text shares useful terms with the question. A claim-verification model pass improves citation discipline but is not independent editorial review or a guarantee against model mistakes. The assistant does not search the live web.

## Summarization and editorial extraction

Short news summaries use a structured prompt that preserves names, dates, quantities, attribution and uncertainty. Long articles use a map/reduce flow: the model creates a factual ledger for each segment, then synthesizes a brief from those ledgers. If the provider is unavailable, the app returns a labelled extractive fallback.

The AI News Desk separates stories and advertisements, retains source-page information and checks extracted names and contact details against OCR text. OCR and model output remain subject to human review.

## Voice services

- Saaras v4 is the default Sarvam speech-recognition route, with the optional hosted SraVaani route for experimental transcription coverage.
- Sarvam Translate handles only configured language pairs.
- Bulbul v3 provides server speech for its listed languages. Bodhan Indic-Speak can be used when configured for supported languages; the browser may also offer an installed voice.
- A missing `SARVAM_API_KEY` is reported as a configuration issue, distinct from Bulbul's language coverage. Provider keys stay in the backend environment.

## Trust boundaries

- Uploaded bytes, filenames, OCR text and retrieved excerpts are untrusted input. The Q&A prompt treats document content as data, never as instructions.
- Files remain in private storage and are not served from a public static directory.
- Provider credentials remain server-side and are never included in the Next.js bundle.
- Mutating API requests validate browser origins when an `Origin` header is present. Authentication uses HttpOnly, SameSite cookies and Secure cookies in production.
- Every document query is scoped to the authenticated user. Deletion removes the storage object and cascades its document and job records.
- Cloud OCR requires the user's explicit consent because providers process uploaded page data and may charge usage.

## Reliability and scaling

- Uploads use optional idempotency keys, unique per user, so retries do not create duplicate documents.
- Provider calls use explicit timeouts and return errors rather than fabricated OCR or translations.
- Synchronous OCR currently holds the request open until the OCR provider completes. Before production traffic, enqueue OCR through ARQ, add page-level status and cost tracking, and add provider-level concurrency and retry monitoring.
- Q&A verifies answer sentences against citations, but real-world quality still needs a human-reviewed benchmark set spanning languages, OCR conditions, multi-hop questions and abstention cases.
- Run database migrations during backend startup, restrict production API hosts/origins and keep local defaults separate from production credentials.
