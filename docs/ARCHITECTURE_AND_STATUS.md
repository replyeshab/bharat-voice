# Student learning architecture and implementation status

**Status snapshot: 15 December 2026.** This document distinguishes implemented code from experimental behavior and planned work. A feature in the repository is not proof that the production deployment has working provider credentials, quotas, workers, storage or browser compatibility.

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
        PDF[PDF / raster image / notes]
        VIDEO[Uploaded lecture]
        TAB[Active browser video tab]
    end
    subgraph API["FastAPI"]
        UPLOAD[Authenticated upload + validation]
        STATUS[Document/job status + retry]
        STUDY[Study summary + derivation explanation]
        QA[Evidence-grounded Q&A]
        TRANS[Document translation]
        LIVE[Live-translation WebSocket]
    end
    subgraph Worker["ARQ document worker"]
        PARSE[PaddleOCR-VL 1.8 / PP-DocLayoutV4]
        ROUTE[Page + region router]
        VISION[Local quantized CPU-only quantized Qwen2.5-VL-3B-3B (CPU)]
        EVIDENCE[Verbatim OCR + unverified candidate store]
    end
    subgraph Models["Private local model bundles"]
        DOCMODEL[document_parser]
        QWEN[local_vision]
        GGUF[local_llm]
        INDIC[indictrans2]
    end
    subgraph Infra["Shared infrastructure"]
        DB[(PostgreSQL)]
        REDIS[(Redis / ARQ)]
        STORE[(Private Backblaze B2)]
    end
    WEB --> PDF --> UPLOAD
    UPLOAD --> STORE
    UPLOAD --> DB
    UPLOAD --> REDIS --> PARSE
    DOCMODEL --> PARSE
    PARSE --> ROUTE --> VISION
    QWEN --> VISION
    PARSE --> EVIDENCE
    VISION --> EVIDENCE
    EVIDENCE --> DB
    STATUS --> DB
    WEB --> STUDY --> GGUF
    WEB --> QA --> DB
    WEB --> TRANS --> INDIC
    STUDY --> INDIC
    EXT --> TAB --> LIVE
    VIDEO --> REDIS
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

PDF and raster-image uploads are stored privately and queued through Redis/ARQ. The production worker routes PDF pages and normalized image pages through the required local PaddleOCR-VL 1.8 / PP-DocLayoutV4 bundle. It preserves structured layout blocks, reading order, page Markdown, region geometry, formulas, tables and chart/image-block text. Explicit handwriting-labelled and low-confidence regions are routed to local CPU-only quantized Qwen2.5-VL-3B for separate original-script transcription candidates; formula crops receive separate LaTeX candidates; diagram/chart/figure regions receive separate visual descriptions. These candidates retain page/region provenance and never overwrite the primary OCR transcript. DOCX/PPTX continue through the local OOXML parser. Legacy hosted-provider selections are ignored by upload and retry paths.

The worker requires all four checksum-verified private B2 bundles: `document_parser`, `local_vision`, `local_llm` and `indictrans2`. IndicTrans2 is not optional; a missing or inaccessible translation archive blocks worker readiness. Missing/incompatible bundles or insufficient CPU RAM for local vision block worker readiness and prevent OCR jobs from being marked complete. The documented floor is 16 GB container RAM for CPU-only inference; GPU offload is disabled. This is a minimum preflight threshold, not a throughput guarantee. The readiness endpoint separately reports API dependencies and ARQ worker heartbeat.

### Summary and learning assistant

The Learning Studio supports quick, detailed and exam-oriented revision notes. The extractive notes preserve verbatim OCR spans and page citations. A local GGUF tutor generates conceptual explanations and numbered derivation walkthroughs; the prompt requires symbol/assumption explanations, source citations and explicit uncertainty when a step is missing or unreadable. Formula OCR evidence is appended to the explanation context only when the primary Paddle formula text can be matched to the normalized source transcript. Qwen/Pix2Text candidates are not promoted to source evidence. A second-pass citation verifier filters unsupported claims; it is a safeguard, not a formal proof of truth. Local IndicTrans2 handles supported offline language pairs.

Learning Q&A uses page-aware BM25 lexical retrieval and a separate claim-verification pass. Optional dense retrieval and reranking must remain disabled until their local model assets are provisioned and retrieval benchmarks justify the resource cost. Automatic concept-map generation remains disabled until a local evidence-checked relation extractor is configured. Handwriting, formulas, chart values and diagram relationships remain experimental until held-out human-reviewed evaluation is complete.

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
| P0 | Document summaries and Q&A | Implemented prototype; deployment and quality gated | Verify local model bundle loading, citation precision, answer support and per-language evaluation |
| P1 | OCR structure and mathematical fidelity | Required PaddleOCR-VL + Qwen pipeline integrated; not quality-certified | Provision all four B2 bundles; evaluate formula exact match, matrix accuracy, handwriting CER/WER and table/layout/region coverage |
| P1 | Better document retrieval | BM25 baseline | Dense + lexical fusion, reranking, Recall@5/MRR/NDCG evaluation |
| P1 | Video transcripts as learning sources | Implemented prototype with optional sampled player-clock provenance | Validate transcript accuracy, timestamp error, browser/site compatibility, cross-session search and long-session behavior |
| P1 | Chrome voice-over latency | Experimental segment pipeline with best-effort media-clock provenance | Validate pause/seek/rate changes in real Chrome; add reconnect/recovery, synchronized TTS scheduling and drift control |
| P2 | External search | Not implemented | Search connector, trusted source filters, answer/source separation and citations |
| P2 | Diagram and figure understanding | Integrated experimental local Qwen candidate path | Provision CPU-only quantized Qwen2.5-VL-3B GGUF model and mmproj; test diagram/flowchart/chart/plot region recall, labels, arrows, relationships and unsupported-description rate |
| P2 | Rich document formats | Local OOXML extraction prototype | Validate real DOCX/PPTX files, images, OMML formulas, chart/SmartArt relationships and page/slide provenance |

There is no honest single completion percentage for the whole platform. Features have different maturity levels, and source code is not deployment verification.

## Quality gates

Use [the accuracy benchmark](ACCURACY_BENCHMARK.md) for dataset design and proposed release thresholds. Use [the production-readiness runbook](PRODUCTION_READINESS.md) for runtime, migration, worker and operational checks. Every quality claim needs a dataset version, held-out sample count, model/provider version and measured result. Do not describe proposed thresholds as attained accuracy.

The backend regression suite protects implementation contracts; it does not replace native-speaker translation review, OCR CER/WER evaluation or human-rated learning outcomes.


## Release gap register (required offline multimodal backbone merged; deployment and accuracy validation pending, 15 December 2026)

This register supersedes older milestone wording above where implementation has advanced. It distinguishes code presence from measured quality and deployed-provider verification.

| Area | Implementation in this branch | Remaining work / release gate |
|---|---|---|
| Handwriting, math and document visuals | Main now requires local PaddleOCR-VL + CPU-only quantized Qwen2.5-VL-3B. Formula crops, explicit handwriting labels, low-confidence text and visual regions have separate candidate routes; original OCR remains immutable. | Upload and checksum all required B2 bundles, validate real worker inference, then run per-script handwriting CER/WER, formula exact-match, matrix/layout coverage and diagram-region metrics. Qwen candidates remain unverified; no handwriting accuracy is claimed. |
| Equation workspace rendering | KaTeX rendering is implemented for inline/display expressions, with plain-text fallback for invalid or unsupported expressions and `trust=false`. | Add visual regression coverage for complex formulas, tables, mixed scripts and mobile overflow; verify accessibility and sanitization. |
| Math-to-speech | A deterministic notation-aware verbalizer and formula read-aloud endpoint reuse the existing configured TTS providers. Common fractions, powers, roots, Greek symbols, operators, sums, integrals and matrices are handled. | Expand notation coverage and run language-specific technical pronunciation review; this is a supported subset, not complete LaTeX semantics. Provider credentials and actual voice output must be verified on the deployed host. |
| Study summaries | Verbatim extractive notes plus a local GGUF conceptual tutor, citation verification and IndicTrans2 translation. Formula OCR evidence is attached to derivation explanations only when verbatim Paddle text matches the primary OCR transcript. | Validate step-by-step derivation quality, formula/symbol preservation, citation coverage, omission and unsupported-claim rates on held-out STEM + multilingual material. No accuracy percentage is established. |
| Retrieval | Ranked BM25 baseline plus optional multilingual dense retrieval, reciprocal-rank fusion and cross-encoder reranking are implemented. The sweep runner now supports per-language results and explicit train/dev/test splits. | Run on human-labelled chunks; select on train/dev and report on source-disjoint test. Optional model paths remain disabled until evaluated on provisioned hardware. No retrieval gain is claimed until measured. |
| Video learning | Uploaded-video dubbing and transcript-backed learning exist. The extension branch adds separately consented, capped frame sampling; text-only visual observations can join speech transcript segments in summary and Q&A. | Validate tab video capture on real Chrome/sites, sample coverage, visual OCR/diagram accuracy and Q&A citation quality. Player-clock values are approximate; synchronized speech scheduling, drift correction, click-to-seek and cross-session search remain open. |
| External search | Not implemented/verified. | Add trusted-source search with source allowlists, date/source metadata, citations, clear separation from user-uploaded evidence and prompt-injection isolation. |
| DOCX/PPTX | Local OOXML extraction now covers paragraphs/tables/slides, common Word OMML formula candidates, accessible image descriptions and related PPTX chart/SmartArt text and speaker notes where present. A human-reference CER/WER scorer is included. | Validate on real-world documents. DOCX flow pagination is not exact; image OCR, OLE equations, diagram relationships and complex layout are not guaranteed. |
| Production operation | API readiness endpoint remains available; a production preflight CLI now checks static configuration, PostgreSQL, migration head, Redis, ARQ heartbeat and optional S3 round-trip. | Run the CLI with real production configuration; separately verify bucket privacy, backups, lifecycle, DNS/TLS, provider quotas, retention/deletion and alerting. This cannot be inferred from GitHub. |

### Confirmed pull-request state

- PR #52 (free local OCR and evidence-grounded study summaries): merged.
- PR #53 (required offline multimodal document-intelligence backbone): superseded by the combined PR #54.
- PR #54 (required PaddleOCR-VL + CPU-only quantized Qwen2.5-VL-3B pipeline, math/diagram/embedded-image handoff and Docker dependency fix): merged to main on 15 December 2026.
- The follow-up derivation-evidence hardening branch is not merged; its CI and model-backed tests must pass before merge.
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

- Document upload requires PostgreSQL, private Backblaze B2 storage and Redis/ARQ.
- Document OCR requires the four local model bundles, matching API/worker runtime dependencies and sufficient CPU RAM. Configure `LOCAL_MODEL_ARTIFACTS_JSON` with real SHA-256 hashes; placeholders are not valid.
- OCR jobs require a running ARQ worker. `/ready` must not be bypassed when the required model bundles are missing; `/health` remains process liveness.
- Study explanations require the local GGUF tutor; offline Indic translation requires the IndicTrans2 bundles. No paid OCR/vision/chat/translation fallback is permitted for this document-intelligence backbone.
- Uploaded-video dubbing requires the configured dubbing provider, a running ARQ worker and working storage for source/output files.
- Chrome live translation requires extension setup, an authenticated short-lived token, an enabled provider realtime speech path and a compatible browser tab.
- Provider quotas, costs, timeouts and deployment topology must be verified in the environment where BharatVoice is hosted.


### New quality and release tooling

The quality scorers and preflight commands are documented in [QUALITY_EVALUATION_RUNBOOK.md](QUALITY_EVALUATION_RUNBOOK.md). The real-Chrome timing protocol is in [VIDEO_CLOCK_VALIDATION.md](VIDEO_CLOCK_VALIDATION.md). They provide executable methods, not benchmark data; no human-reviewed corpus or production credentials are committed to this public repository.
