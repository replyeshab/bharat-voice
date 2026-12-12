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

The live extension is segment-based. Translation and TTS can lag behind the video. It does not yet schedule translated speech against the actual video media clock, preserve a synchronized speaker timeline, automatically pause/seek the media element or correct long-term audio/video drift. YouTube hostname detection is not a compatibility guarantee; DRM-protected, restricted and site-specific playback modes still need real-browser testing. With the explicit transcript-storage consent, finalized transcript segments and translated text are persisted to the student's private Video Learning library. Raw tab audio/video are not persisted.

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
| P1 | Video transcripts as learning sources | Implemented prototype | Validate transcript accuracy, media-clock alignment, cross-session search and long-session behavior |
| P1 | Chrome voice-over latency | Experimental segment pipeline | Incremental TTS, reconnect/recovery, media-clock scheduling and drift control |
| P2 | External search | Not implemented | Search connector, trusted source filters, answer/source separation and citations |
| P2 | Diagram and figure understanding | Implemented prototype | Improve region recall, source-region viewing, description faithfulness and held-out visual evaluation |
| P2 | Rich document formats | Not implemented | PPTX/DOCX parsing and shared evidence units |

There is no honest single completion percentage for the whole platform. Features have different maturity levels, and source code is not deployment verification.

## Quality gates

Use [the accuracy benchmark](ACCURACY_BENCHMARK.md) for dataset design and proposed release thresholds. Use [the production-readiness runbook](PRODUCTION_READINESS.md) for runtime, migration, worker and operational checks. Every quality claim needs a dataset version, held-out sample count, model/provider version and measured result. Do not describe proposed thresholds as attained accuracy.

The backend regression suite protects implementation contracts; it does not replace native-speaker translation review, OCR CER/WER evaluation or human-rated learning outcomes.

## Operational dependencies

- Document upload requires PostgreSQL, private storage and a configured OCR provider.
- OCR jobs require a reachable Redis instance and a running ARQ worker. `/ready` now returns 503 when the worker heartbeat is absent; `/health` remains the process liveness endpoint.
- Educational summaries, learning Q&A and translation require configured provider credentials.
- Uploaded-video dubbing requires the configured dubbing provider, a running ARQ worker and working storage for source/output files.
- Chrome live translation requires extension setup, an authenticated short-lived token, an enabled provider realtime speech path and a compatible browser tab.
- Provider quotas, costs, timeouts and deployment topology must be verified in the environment where BharatVoice is hosted.
