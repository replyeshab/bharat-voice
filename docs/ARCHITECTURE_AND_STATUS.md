# Student learning architecture and implementation status

**Status snapshot: 12 December 2026.** This document distinguishes implemented code from experimental behavior and planned work. A feature in the repository is not proof that the production deployment has working provider credentials, quotas, workers, storage or browser compatibility.

## Product rule

BharatVoice is a student-first multilingual learning workspace. Its core loop is:

1. Upload notes, textbook pages, assignments or a PDF.
2. Extract and preserve source content, page boundaries and uncertainty.
3. Generate structured study notes in the student's language.
4. Ask questions and request explanations grounded in selected evidence.
5. Translate study material while keeping the original source available.
6. Learn from videos through uploaded-video dubbing or the experimental Chrome live voice-over.

Avoid separate products for newspapers, readers, voice chat and Q&A. Old URLs redirect to the Study Workspace or Settings so saved links remain useful.

## Current architecture

~~~mermaid
flowchart TB
    subgraph Client["Student-facing clients"]
        WEB[Next.js Study Workspace]
        EXT[Chrome MV3 extension]
    end

    subgraph Intake["Source intake"]
        PDF[PDF / image / notes]
        VIDEO[Uploaded lecture]
        TAB[Active browser video tab]
    end

    subgraph Backend["FastAPI backend"]
        DOC[Document upload and OCR API]
        EDU[Educational summary service]
        QA[Learning Q&A and claim verification]
        TRANS[Document translation]
        DUB[Uploaded-video dubbing API]
        LIVE[Live-translation WebSocket]
    end

    subgraph Infra["Shared infrastructure"]
        DB[(PostgreSQL)]
        REDIS[(Redis / ARQ)]
        STORE[(Private object storage)]
    end

    subgraph Providers["Configured providers"]
        OCR[Google Vision / Bodhan / Sarvam Vision]
        SARVAM[Sarvam translation, chat, speech and dubbing]
        SPEECH[Configured Gemini / SraVaani speech fallback]
    end

    WEB --> PDF
    PDF --> DOC --> OCR
    DOC --> DB
    DOC --> STORE
    WEB --> EDU --> SARVAM
    WEB --> QA --> DB
    QA --> SARVAM
    WEB --> TRANS --> SARVAM
    WEB --> DUB --> REDIS
    REDIS --> SARVAM
    SARVAM --> STORE
    EXT --> TAB --> LIVE
    LIVE --> SARVAM
    LIVE --> SPEECH
    LIVE --> EXT
~~~

### Existing data and service ownership

| Component | Responsibility | Status |
|---|---|---|
| `Document` | User-owned PDF/image metadata, OCR provider, extracted text, optional structured page layout, source language and processing state | Implemented |
| `Job` | Queued document processing and retries | Implemented |
| `Translation` | Saved source/target text linked to a document where applicable | Implemented |
| `VideoDubbingProject` | Uploaded source video, provider job, dubbed output and optional subtitle object keys | Implemented |
| Educational summarizer | Structured extraction/synthesis for quick, detailed and exam summaries | Implemented prototype |
| Learning retrieval | Page-aware BM25 chunking/ranking across selected documents | Implemented |
| Claim verification | A second model pass checks each answer sentence against cited evidence | Implemented prototype |
| Chrome live YouTube voice-over | Realtime speech recognition, translation, TTS and active-tab playback; YouTube host is identified in the popup | Experimental |
| Timestamped video source model | Persistent transcript segments with time offsets | Not implemented |

The previous newspaper/editorial cache has been removed from the current model through an additive, reversible migration. Historical migrations remain unchanged so existing database upgrade paths are preserved.

## Current accuracy boundary

### Document pipeline

PDF/image uploads are stored privately and queued through Redis/ARQ; the upload request no longer waits for a paid OCR provider call. The worker dispatches the saved provider selection to Google Vision, Bodhan or Sarvam Vision Document AI. The readiness endpoint reports database, Redis and ARQ worker heartbeat separately. A failed OCR job can be explicitly retried after fresh cost consent.

For Sarvam Vision documents, the application stores structured page blocks, reading order, bounding boxes and confidence in addition to OCR text. The optional Pix2Text route detects formula/figure/table candidates, and selected crops are inspected by GLM-5.3 Flash. Candidate formulas and descriptions remain unverified and require human review. The application still does not have exact formula verification, table-cell extraction guarantees or measured diagram accuracy; local Pix2Text remains opt-in.

### Summary and learning assistant

The Learning Studio supports three educational summary styles: quick, detailed and exam-oriented. Learning Q&A accepts up to five selected documents and optional page ranges. It uses a two-pass BM25 lexical retriever, generates an answer from retrieved evidence, and checks claim support in a second model call.

The current retriever is **BM25 lexical search**, not dense retrieval, hybrid search, cross-encoder reranking or multimodal RAG. The claim-verification pass is a model-assisted check, not a formal proof of truth. Summary and answer quality still require held-out, human-reviewed evaluation.

### Video workflows

**Uploaded-video dubbing:** a provider job processes a user-uploaded video asynchronously. The application tracks status and exposes the dubbed MP4 and subtitle export when supplied by the provider.

**Chrome live YouTube voice-over:** the learner opens a YouTube lecture and starts capture from the extension popup. The popup recognizes YouTube hostnames for clearer guidance, while audio capture uses Chrome's generic active-tab capture API. A Chrome offscreen document captures tab audio, converts it to mono 16 kHz PCM frames and streams them to the backend. The backend relays realtime speech recognition, persists each finalized source transcript segment with its translated text and audio-relative offsets, then synthesizes target-language audio. The extension plays translated audio while the captured original tab speech is muted. A video upload is not required. Raw tab audio and video are not stored.

The live extension remains segment-based: translation and TTS can lag behind the video and are not scheduled against its playback clock. The extension samples the visible HTML video element's currentTime, playback rate, pause state and seek epoch. The backend maps finalized speech-recognition audio offsets to sampled player-clock estimates, persists optional video start/end offsets and the mapping method, and exposes them in transcript, summary and Q&A citations. It refuses interpolation across seeks and leaves timestamps absent when samples are too sparse or ambiguous. These are approximate player-clock references, not frame-accurate timestamps or guaranteed seek links. Automatic pause/seek, synchronized voice scheduling and long-term drift correction are still not implemented. YouTube hostname detection is not a compatibility guarantee; DRM-protected, restricted and site-specific playback modes still need real-browser testing. With explicit transcript-storage consent, finalized transcript segments and translated text are persisted to the student's private Video Learning library. Raw tab audio/video are not persisted.

## Target shared learning model

PDFs and videos feed the same study-summary and learning-assistant patterns. Video transcript segments are currently retrieved with the BM25 lexical baseline and include audio-relative provenance.

~~~mermaid
flowchart TD
    A[PDF / image / notes] --> B[Document extraction]
    C[Video tab / uploaded lecture] --> D[Speech transcript with timestamps]
    B --> E[Learning source]
    D --> E
    E --> F[Evidence units]
    F --> G[Summary service]
    F --> H[BM25 + dense retrieval]
    H --> I[Grounded conceptual Q&A]
    G --> J[Revision notes]
    I --> K[Explanation with citations]
    D --> L[Video time citations]
    L --> I
~~~

A future evidence unit should carry at least:
- source kind (document page/region or video segment),
- source owner and source identifier,
- extracted text,
- page number or start/end timestamp,
- original storage/region reference where available,
- source language, extraction method and uncertainty.

This is a target data contract, not a current database model.

## Status and next milestones

| Priority | Workstream | Current status | Acceptance work |
|---|---|---|---|
| P0 | Student-first information architecture | Implemented | One Study Workspace; legacy route redirects; remove editorial-only modules and labels |
| P0 | Document summaries and Q&A | Prototype exists | Ground-truth summary tests, citation precision, answer support and per-language evaluation |
| P1 | OCR structure and mathematical fidelity | Partial | Formula exact match, matrix entry accuracy, table/layout/region preservation |
| P1 | Better document retrieval | BM25 baseline | Dense + lexical fusion, reranking, Recall@5/MRR/NDCG evaluation |
| P1 | Video transcripts as learning sources | Implemented prototype with optional sampled player-clock provenance | Validate transcript accuracy, timestamp error, browser/site compatibility, cross-session search and long-session behavior |
| P1 | Chrome voice-over latency | Experimental segment pipeline with best-effort media-clock provenance | Validate pause/seek/rate changes in real Chrome; add reconnect/recovery, synchronized TTS scheduling and drift control |
| P2 | External search | Not implemented | Search connector, trusted source filters, answer/source separation and citations |
| P2 | Diagram and figure understanding | Implemented prototype | Improve region recall, source-region viewing, description faithfulness and held-out visual evaluation |
| P2 | Rich document formats | Not implemented | PPTX/DOCX parsing and shared evidence units |

There is no honest single completion percentage for the whole platform. Features have different maturity levels, and source code is not deployment verification.

## Quality gates

Use [the accuracy benchmark](ACCURACY_BENCHMARK.md) for dataset design and proposed release thresholds. Use [the production-readiness runbook](PRODUCTION_READINESS.md) for runtime, migration, worker and operational checks. Every quality claim needs a dataset version, held-out sample count, model/provider version and measured result. Do not describe proposed thresholds as attained accuracy.

The backend regression suite protects implementation contracts; it does not replace native-speaker translation review, OCR CER/WER evaluation or human-rated learning outcomes.


## Release gap register (verified against `main`, 13 December 2026)

This register supersedes older milestone wording above where implementation has advanced. It distinguishes code presence from measured quality and deployed-provider verification.

| Area | Verified status on `main` | Remaining work / release gate |
|---|---|---|
| Mathematical OCR and equation presentation | Candidate formula/figure/table regions and optional Pix2Text + visual inspection exist. KaTeX rendering and candidate-specific read-aloud are implemented. Offline CER/WER, LaTeX, matrix and region metrics are now executable in `app/evaluation/document_quality.py`. | Run the scorer on held-out handwritten/printed math with human-reviewed formulas and boxes. Candidate status remains unverified; candidate agreement and rendering are not mathematical verification. |
| Equation workspace rendering | KaTeX rendering is implemented for inline/display expressions, with plain-text fallback for invalid or unsupported expressions and `trust=false`. | Add visual regression coverage for complex formulas, tables, mixed scripts and mobile overflow; verify accessibility and sanitization. |
| Math-to-speech | A deterministic notation-aware verbalizer and formula read-aloud endpoint reuse the existing configured TTS providers. Common fractions, powers, roots, Greek symbols, operators, sums, integrals and matrices are handled. | Expand notation coverage and run language-specific technical pronunciation review; this is a supported subset, not complete LaTeX semantics. Provider credentials and actual voice output must be verified on the deployed host. |
| Study summaries | Quick, detailed and exam-oriented structured extraction/synthesis exist. Formula/matrix fields and uncertainty handling are part of the extraction contract. | Add section-level output anchors and a held-out human-reviewed STEM + multilingual dataset. Measure concept coverage, formula/number preservation, important omission and unsupported-claim rates. No accuracy percentage is currently established. |
| Retrieval | Ranked BM25 baseline plus optional multilingual dense retrieval, reciprocal-rank fusion and cross-encoder reranking are implemented. The sweep runner now supports per-language results and explicit train/dev/test splits. | Run on human-labelled chunks; select on train/dev and report on source-disjoint test. Optional model paths remain disabled until evaluated on provisioned hardware. No retrieval gain is claimed until measured. |
| Video learning | Uploaded-video dubbing and transcript-backed learning exist. Live Chrome transcript segments can carry optional seek-epoch-aware player-clock estimates into transcript, summary and Q&A provenance. An offline timing scorer and real-Chrome test protocol are now included. | Run on a real Chrome profile across pause/seek/rate/source-replacement scenarios and report coverage/error. Estimates are not frame-accurate; synchronized speech scheduling, drift correction, click-to-seek and cross-session search remain open. |
| External search | Not implemented/verified. | Add trusted-source search with source allowlists, date/source metadata, citations, clear separation from user-uploaded evidence and prompt-injection isolation. |
| DOCX/PPTX | Local OOXML extraction now covers paragraphs/tables/slides, common Word OMML formula candidates, accessible image descriptions and related PPTX chart/SmartArt text and speaker notes where present. A human-reference CER/WER scorer is included. | Validate on real-world documents. DOCX flow pagination is not exact; image OCR, OLE equations, diagram relationships and complex layout are not guaranteed. |
| Production operation | API readiness endpoint remains available; a production preflight CLI now checks static configuration, PostgreSQL, migration head, Redis, ARQ heartbeat and optional S3 round-trip. | Run the CLI with real production configuration; separately verify bucket privacy, backups, lifecycle, DNS/TLS, provider quotas, retention/deletion and alerting. This cannot be inferred from GitHub. |

### Confirmed pull-request state

- PR #34 (OCR reliability and transcript-backed video learning): merged.
- PR #33 (multimodal STEM document intelligence): merged.
- PR #26 (accuracy-first foundation): merged.
- PR #24 (structured study notes): merged.
- PR #5 (RAG evaluation reporting): merged.
- PR #36 (ranked hybrid retrieval and parameter evaluation): merged.
- PR #37 (KaTeX equation rendering and formula read-aloud): merged.
- PR #38 (local DOCX/PPTX ingestion): merged; backend and frontend CI passed.
- PR #4 (revert Vercel Web Analytics): remains open and is unrelated to the AI capability gaps. Do not merge it as part of the learning-platform release without a separate product decision.

### Release decision

BharatVoice is **feature-rich but not yet quality-certified or operationally verified as production-ready**. Passing backend/frontend CI is a software regression signal only. A release may claim a capability as implemented only when the UI/API path is present; claim it as validated only after the acceptance dataset and run record exist; claim production-ready only after the deployment checklist passes on the actual host.

## Operational dependencies

- Document upload requires PostgreSQL, private storage and a configured OCR provider.
- OCR jobs require a reachable Redis instance and a running ARQ worker. `/ready` now returns 503 when the worker heartbeat is absent; `/health` remains the process liveness endpoint.
- Educational summaries, learning Q&A and translation require configured provider credentials.
- Uploaded-video dubbing requires the configured dubbing provider, a running ARQ worker and working storage for source/output files.
- Chrome live translation requires extension setup, an authenticated short-lived token, an enabled provider realtime speech path and a compatible browser tab.
- Provider quotas, costs, timeouts and deployment topology must be verified in the environment where BharatVoice is hosted.


### New quality and release tooling

The quality scorers and preflight commands are documented in [QUALITY_EVALUATION_RUNBOOK.md](QUALITY_EVALUATION_RUNBOOK.md). The real-Chrome timing protocol is in [VIDEO_CLOCK_VALIDATION.md](VIDEO_CLOCK_VALIDATION.md). They provide executable methods, not benchmark data; no human-reviewed corpus or production credentials are committed to this public repository.
