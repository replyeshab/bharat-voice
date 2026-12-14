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
        OCR[Local Tesseract + native PDF text]
        SARVAM[Sarvam translation, chat, speech and dubbing]
        SPEECH[Configured Gemini / SraVaani speech fallback]
    end

    WEB --> PDF
    PDF --> DOC --> OCR
    DOC --> DB
    DOC --> STORE
    WEB --> EDU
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
| Educational summarizer | Free offline extractive selection with exact source-span checks and page citations | Implemented prototype |
| Learning retrieval | Page-aware BM25 chunking/ranking across selected documents | Implemented |
| Claim verification | A second model pass checks each answer sentence against cited evidence | Implemented prototype |
| Chrome live YouTube voice-over | Realtime speech recognition, translation, TTS and active-tab playback; YouTube host is identified in the popup | Experimental |
| Timestamped video source model | Persistent speech and visual transcript segments with audio offsets, approximate player-clock offsets and separate visual-consent state | Implemented prototype |

The previous newspaper/editorial cache has been removed from the current model through an additive, reversible migration. Historical migrations remain unchanged so existing database upgrade paths are preserved.

## Current accuracy boundary

### Document pipeline

PDF/image uploads are stored privately and queued through Redis/ARQ. Searchable PDFs retain their embedded text layer; scanned PDF pages and raster images run through local Tesseract with installed language data. The worker stores page markers, line-level text, reading order, bounding boxes, recognizer confidence and explicit review flags. DOCX/PPTX continue through the local OOXML parser. New uploads and retries ignore legacy hosted-provider selections and use the local path. The readiness endpoint reports database, Redis and ARQ worker heartbeat separately.

Low-confidence lines are marked for human review. An optional TrOCR route can produce a separate English candidate only when its model files are already mounted locally; the runtime uses local-only model loading and never replaces original OCR. Tesseract confidence is a routing signal, not calibrated correctness probability. The current implementation does not claim reliable cursive handwriting, exact formula recognition, matrix-cell/table extraction or diagram understanding.

### Summary and learning assistant

The Learning Studio supports three free offline study-note styles: quick, detailed and exam-oriented. The summary engine ranks and selects verbatim OCR source spans, checks every factual bullet against normalized source text and keeps page references. It does not call a hosted LLM or translation API; output remains in the source language. This is an extractive anti-hallucination baseline, not an abstractive explanation engine. Learning Q&A accepts up to five selected documents and optional page ranges. It uses a two-pass BM25 lexical retriever, generates an answer from retrieved evidence, and checks claim support in a second model call.

The current default retriever is **BM25 lexical search**; optional dense retrieval and reranking remain disabled until benchmarked. Low-confidence OCR observations are exposed as review metadata in the study summary response. The optional local handwriting transcription remains an unverified candidate. Hosted visual-model inspection is not called from the offline OCR or summary route. Automatic concept-map generation is disabled in offline mode rather than inventing relationships. The Q&A claim-verification pass in the separate assistant feature remains model-assisted, not a formal proof of truth. All OCR, summary, visual and answer quality still require held-out human-reviewed evaluation.

### Video workflows

**Uploaded-video dubbing:** a provider job processes a user-uploaded video asynchronously. The application tracks status and exposes the dubbed MP4 and subtitle export when supplied by the provider.

**Chrome live video voice-over and optional frame analysis:** the learner starts capture from the extension popup. The offscreen document captures tab audio, converts it to mono 16 kHz PCM frames and streams them to the backend for realtime speech recognition, translation and target-language TTS. The extension plays translated speech while the original tab speech is muted. With a separate, unchecked visual-processing consent, the extension also requests the tab's video track and sends up to 60 reduced JPEG samples at roughly 30-second intervals. The backend validates and rate-limits frames, runs the configured vision model, and saves only bounded text observations and approximate player times as visual transcript segments; sampled image bytes are not persisted. Video capture may be unavailable on restricted/DRM players and falls back to audio-only translation.

The live extension remains segment-based: translation and TTS can lag behind the video and are not scheduled against its playback clock. The extension samples the visible HTML video element's currentTime, playback rate, pause state and seek epoch; sampled player-clock estimates are persisted with speech transcript segments when interpolation is safe. If the learner separately consents to visual analysis, periodic frame observations are stored as text-only visual segments with approximate video times. The session records whether visual consent was granted. These observations may describe slide text, formulas, diagrams and visible handwriting, but remain model-generated and unverified. The current cap is 60 frames per session. Raw tab audio, video and sampled image bytes are not persisted. Frame-accurate subtitles, automatic pause/seek, synchronized voice scheduling and long-term drift correction are not implemented. YouTube hostname detection is not a compatibility guarantee; actual Chrome, DRM and site-specific behavior still need testing.

## Target shared learning model

PDFs and videos feed the same study-summary and learning-assistant patterns. Document evidence can include cached visual-region observations alongside OCR text; video sessions can include sampled-frame observations alongside speech transcript segments. Both remain explicitly qualified and source-addressable. The default retriever remains BM25 until optional dense/reranker paths are evaluated.

~~~mermaid
flowchart TD
    A[PDF / image / handwritten notes] --> B[OCR + layout extraction]
    B --> C[Selected visual crops and handwriting candidates]
    D[Video tab] --> E[Speech transcript]
    D --> F[Separately consented sampled frames]
    C --> G[Unverified visual evidence]
    E --> H[Transcript evidence]
    F --> G
    G --> I[Shared learning evidence]
    H --> I
    I --> J[Summary and concept-map generation]
    I --> K[BM25 grounded Q&A]
    J --> L[Study notes + SVG concept map]
    K --> M[Answers with text/visual source citations]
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
| P1 | OCR structure and mathematical fidelity | Partial | Formula exact match, matrix entry accuracy, handwriting CER/WER and table/layout/region preservation |
| P1 | Better document retrieval | BM25 baseline | Dense + lexical fusion, reranking, Recall@5/MRR/NDCG evaluation |
| P1 | Video transcripts as learning sources | Implemented prototype with optional sampled player-clock provenance | Validate transcript accuracy, timestamp error, browser/site compatibility, cross-session search and long-session behavior |
| P1 | Chrome voice-over latency | Experimental segment pipeline with best-effort media-clock provenance | Validate pause/seek/rate changes in real Chrome; add reconnect/recovery, synchronized TTS scheduling and drift control |
| P2 | External search | Not implemented | Search connector, trusted source filters, answer/source separation and citations |
| P2 | Diagram and figure understanding | Partial prototype | Improve region recall, source-region viewing, graph layout and description faithfulness; measure labels, relationship accuracy and unsupported details |
| P2 | Rich document formats | Not implemented | PPTX/DOCX parsing and shared evidence units |

There is no honest single completion percentage for the whole platform. Features have different maturity levels, and source code is not deployment verification.

## Quality gates

Use [the accuracy benchmark](ACCURACY_BENCHMARK.md) for dataset design and proposed release thresholds. Use [the production-readiness runbook](PRODUCTION_READINESS.md) for runtime, migration, worker and operational checks. Every quality claim needs a dataset version, held-out sample count, model/provider version and measured result. Do not describe proposed thresholds as attained accuracy.

The backend regression suite protects implementation contracts; it does not replace native-speaker translation review, OCR CER/WER evaluation or human-rated learning outcomes.


## Release gap register (free offline OCR and summary branch pending CI and deployment validation, 14 December 2026)

This register supersedes older milestone wording above where implementation has advanced. It distinguishes code presence from measured quality and deployed-provider verification.

| Area | Implementation in this branch | Remaining work / release gate |
|---|---|---|
| Handwriting, math and document visuals | Candidate formula/figure/table regions, Pix2Text and visual inspection exist. A supplementary vision pass now targets explicit handwriting tags and low-confidence OCR regions; cached observations are available to summaries and document Q&A as unverified evidence. | Run handwritten CER/WER, formula, matrix, layout and region metrics on held-out human-reviewed pages. Candidate status remains unverified; VLM transcription is not a dedicated handwriting OCR guarantee. |
| Equation workspace rendering | KaTeX rendering is implemented for inline/display expressions, with plain-text fallback for invalid or unsupported expressions and `trust=false`. | Add visual regression coverage for complex formulas, tables, mixed scripts and mobile overflow; verify accessibility and sanitization. |
| Math-to-speech | A deterministic notation-aware verbalizer and formula read-aloud endpoint reuse the existing configured TTS providers. Common fractions, powers, roots, Greek symbols, operators, sums, integrals and matrices are handled. | Expand notation coverage and run language-specific technical pronunciation review; this is a supported subset, not complete LaTeX semantics. Provider credentials and actual voice output must be verified on the deployed host. |
| Study summaries | Quick, detailed and exam-oriented structured extraction/synthesis exist. Formula/matrix fields and uncertainty handling are part of the extraction contract. Document and video summaries can return a bounded concept graph rendered as an SVG diagram. | Validate concept coverage, graph node/edge correctness, formula/number preservation, important omission and unsupported-claim rates on held-out STEM + multilingual material. No accuracy percentage is currently established. |
| Retrieval | Ranked BM25 baseline plus optional multilingual dense retrieval, reciprocal-rank fusion and cross-encoder reranking are implemented. The sweep runner now supports per-language results and explicit train/dev/test splits. | Run on human-labelled chunks; select on train/dev and report on source-disjoint test. Optional model paths remain disabled until evaluated on provisioned hardware. No retrieval gain is claimed until measured. |
| Video learning | Uploaded-video dubbing and transcript-backed learning exist. The extension branch adds separately consented, capped frame sampling; text-only visual observations can join speech transcript segments in summary and Q&A. | Validate tab video capture on real Chrome/sites, sample coverage, visual OCR/diagram accuracy and Q&A citation quality. Player-clock values are approximate; synchronized speech scheduling, drift correction, click-to-seek and cross-session search remain open. |
| External search | Not implemented/verified. | Add trusted-source search with source allowlists, date/source metadata, citations, clear separation from user-uploaded evidence and prompt-injection isolation. |
| DOCX/PPTX | Local OOXML extraction now covers paragraphs/tables/slides, common Word OMML formula candidates, accessible image descriptions and related PPTX chart/SmartArt text and speaker notes where present. A human-reference CER/WER scorer is included. | Validate on real-world documents. DOCX flow pagination is not exact; image OCR, OLE equations, diagram relationships and complex layout are not guaranteed. |
| Production operation | API readiness endpoint remains available; a production preflight CLI now checks static configuration, PostgreSQL, migration head, Redis, ARQ heartbeat and optional S3 round-trip. | Run the CLI with real production configuration; separately verify bucket privacy, backups, lifecycle, DNS/TLS, provider quotas, retention/deletion and alerting. This cannot be inferred from GitHub. |

### Confirmed pull-request state

- Existing PRs #34 (OCR reliability and transcript-backed video learning) and the previously confirmed release PRs remain merged on main. The new multimodal-learning-quality branch is separate and has not yet been merged; its CI and browser validation are pending.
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
