# BharatVoice Architecture and Project Status

> **Status snapshot: 12 December 2026.** This document distinguishes code-backed capabilities from prototypes, operational dependencies, and planned work. A feature being present in the repository does not prove that the public deployment has its provider credentials, quotas, workers, or storage configured.

## 1. System overview

BharatVoice combines its original multilingual news-accessibility workflow with an education-focused Learning Studio and an experimental browser live-translation extension.

### High-level architecture

\`\`\`mermaid
flowchart TB
    U[ Learner / Reader ]
    subgraph Clients
      WEB[Web application]
      EXT[Chrome MV3 extension]
    end
    subgraph Backend
      API[FastAPI application]
      OCR[Document and scene OCR adapters]
      NEWS[News extraction and lexical retrieval]
      EDU[Structured study-note pipeline]
      QA[Grounded Q&A and citation checks]
      LIVE[Live-translation WebSocket]
      WORKER[ARQ background worker]
    end
    subgraph Providers
      VISION[Google Vision / optional Bodhan OCR]
      SARVAM[ Sarvam chat, translate, STT and TTS ]
      DUB[ Sarvam video dubbing ]
    end
    subgraph Storage
      DB[(Database)]
      REDIS[(Redis / job queue)]
      OBJECT[(Private object storage)]
    end
    U --> WEB
    U --> EXT
    WEB --> API
    EXT <-->|Authenticated WebSocket| LIVE
    API --> OCR
    OCR --> VISION
    API --> NEWS
    API --> EDU
    API --> QA
    EDU --> SARVAM
    QA --> SARVAM
    NEWS --> SARVAM
    LIVE --> SARVAM
    API --> DB
    API --> REDIS
    API --> OBJECT
    REDIS --> WORKER
    WORKER --> DUB
    WORKER --> OBJECT
\`\`\`

The diagram shows logical responsibilities, not a claim that every provider is enabled in every deployment.

## 2. Document and learning pipeline

### Current implemented document flow

\`\`\`mermaid
flowchart TD
    A[PDF / image / scanned notes] --> B{Input type}
    B -->|Searchable PDF| C[Extract embedded text]
    B -->|Scanned PDF or image| D[Consent-gated OCR]
    D --> E[Google Vision or optional Bodhan]
    C --> F[Page-aware extracted text]
    E --> F
    F --> G{Product workflow}
    G -->|News| H[News extraction and story organization]
    H --> I[BM25 retrieval and news Q&A]
    G -->|Learning Studio| J[Page-aware chunking]
    J --> K[Structured knowledge extraction]
    K --> L[Grounded synthesis]
    L --> M[Quick / Detailed / Exam notes]
    I --> N[Grounded answer + citation validation]
    M --> O[Page references]
    N --> O
    O --> P[Web application]
\`\`\`

**What is implemented:** PDF/image intake, OCR adapters, page-aware text handling, multilingual translation, structured study-note extraction and synthesis, and document-grounded Q&A. Learning Q&A currently uses lexical BM25 retrieval and page references; do not describe it as dense-vector or multimodal retrieval.

### Target multimodal document flow (planned)

\`\`\`mermaid
flowchart TD
    A[PDF / image / notes] --> B[Layout-aware page analysis]
    B --> C[Text blocks, tables, formulas]
    B --> D[Figure and diagram detection]
    D --> E[Original figure crops + page coordinates]
    D --> F[OCR and visual descriptions]
    C --> G[Text chunk index]
    F --> H[Figure metadata and visual index]
    E --> I[Original figure store]
    G --> J[Hybrid retrieval]
    H --> J
    J --> K[Rank fusion and reranking]
    K --> L[Relevant text + original figures]
    I --> L
    L --> M[Multimodal grounded synthesis]
    M --> N[Study notes with diagrams inline]
    M --> O[Visual Q&A with page / figure citations]
\`\`\`

The target design keeps the original image crop and its page/bounding-box provenance. OCR and captions help search, while the original crop is supplied to a vision-language model for interpretation. Text and visual retrieval should be fused; image embeddings alone are not sufficient to understand a complex technical diagram.

## 3. Chrome live speech translation

### Current prototype flow

\`\`\`mermaid
sequenceDiagram
    participant Learner
    participant Extension as Chrome extension
    participant API as BharatVoice backend
    participant STT as Saaras realtime STT
    participant MT as Sarvam Translate
    participant TTS as Bulbul TTS
    Learner->>Extension: Start + consent
    Extension->>Extension: Capture selected tab; convert to mono 16 kHz PCM
    Extension->>API: Authenticated WebSocket audio frames
    API->>STT: Stream audio
    STT-->>API: Partial and finalized transcript
    API->>MT: Translate finalized segment
    MT-->>API: Translated text
    API->>TTS: Synthesize translated segment
    TTS-->>API: WAV audio
    API-->>Extension: Text + WAV segment
    Extension->>Extension: Queue and play translated audio
\`\`\`

The current implementation is **near-real-time and segment-based**, not simultaneous word-level dubbing. It waits for a finalized speech segment before translation and TTS. Playback is sequential, and the prototype does not align translated audio to video timestamps or correct drift against the source media timeline.

### Target low-latency synchronized flow (planned)

\`\`\`mermaid
flowchart TD
    A[Captured tab audio] --> B[Streaming audio frames]
    B --> C[Incremental STT with timestamps]
    C --> D[Partial transcript buffer]
    D --> E[Incremental translation]
    E --> F[Streaming / chunked TTS]
    C --> G[Source segment timing]
    E --> H[Target segment timing estimate]
    F --> I[Timestamp-aware playback scheduler]
    G --> I
    H --> I
    I --> J[Bounded jitter buffer]
    J --> K[Translated audio output]
    K --> L[Latency and drift monitor]
    L --> I
\`\`\`

The target requires provider support for incremental output, chunk sequencing, timestamp propagation, cancellation/revision of partial segments, bounded buffering, and a policy for late audio (delay video, skip stale speech, or allow drift). It must be measured end-to-end; streaming TTS alone does not guarantee lip-sync or zero latency.

## 4. Implementation status

| Component | Repository status | Remaining work |
|---|---|---|
| Newspaper OCR and accessibility | Implemented workflow | Broader language/document QA and production monitoring |
| PDF and image ingestion for learning | Implemented prototype | Layout-aware extraction and robust edge-case handling |
| Structured educational summaries | Implemented prototype | Held-out evaluation for concept coverage, formula fidelity and citation precision |
| Document Q&A and follow-ups | Implemented; lexical BM25 | Dense retrieval, hybrid fusion, reranking and broader multilingual evaluation |
| Diagram/figure extraction | Not yet implemented as a full pipeline | Detect figures, crop originals, retain coordinates and link figures to nearby text |
| Multimodal retrieval and visual Q&A | Planned | Text + visual indexes, rank fusion, multimodal evidence assembly and evaluation |
| Inline original diagrams in notes | Planned | Render source figure crops beside the relevant generated explanation |
| Uploaded-video dubbing | Implemented asynchronous workflow | Operational validation, failure/retry UX and quality evaluation |
| Chrome tab live translation | Experimental segment-based prototype | Browser compatibility testing, latency instrumentation and reliability hardening |
| Timestamp-synchronized live dubbing | Not implemented | Incremental translation/TTS, media-clock alignment and drift control |
| Lecture transcript, notes and timestamp Q&A | Planned | Persist transcript segments and reuse structured note pipeline with time citations |
| RAG evaluation harness | Implemented offline harness | Build representative held-out datasets and record human-reviewed results |
| Production readiness | Not established by code inspection | Verify deployment configuration, provider quotas, storage, monitoring, security and E2E tests |

### How much is done?

There is no defensible single completion percentage for the whole product: the repository contains multiple workflows at different maturity levels, and code presence is not deployment verification. The clearest summary is:

- **Working code paths / prototypes:** OCR and news workflow, educational document summarization, lexical document Q&A, asynchronous uploaded-video dubbing, and experimental Chrome tab translation.
- **Partially complete:** multilingual quality, operational reliability, evaluation coverage, and live translation latency/playback behavior.
- **Major planned capabilities:** multimodal diagram retrieval, inline original diagrams in generated notes, synchronized live dubbing, and lecture intelligence.

The merged Learning Studio, structured notes, and Chrome extension work is recorded in PRs #22, #23 and #24. These merges establish repository history, not production acceptance tests.

## 5. Prioritized future work

### P0 — Make the current foundation dependable
1. Add end-to-end tests for document upload → OCR → summary/Q&A, including scanned PDFs, tables, formulas, multiple languages and provider failures.
2. Build a held-out evaluation set; report retrieval metrics plus human-reviewed faithfulness, citation support, formula fidelity and concept coverage.
3. Instrument live translation latency by stage (capture, STT finalization, translation, TTS, playback) and test real supported sites.
4. Harden queue cancellation, reconnect behavior, stale-segment handling, audio quality and user-visible failure recovery.

### P1 — Multimodal documents and diagram-preserving notes
1. Add page-layout analysis and figure/diagram detection with source page coordinates.
2. Store original figure crops and connect them to nearby text chunks and captions.
3. Add multilingual text embeddings and visual embeddings alongside BM25; fuse candidates and rerank.
4. Pass retrieved original crops and text evidence to a vision-language model.
5. Render diagrams inline in the relevant summary sections with page/figure citations.
6. Evaluate diagram question answering and diagram-to-explanation alignment on a curated set.

### P2 — Synchronized live translation and lecture intelligence
1. Prototype incremental translation and streaming/chunked TTS with sequence IDs and cancellation.
2. Carry source timestamps through translation and TTS; estimate target audio duration.
3. Add a jitter buffer and media-clock-aware scheduler with explicit late-segment policy.
4. Measure end-to-end latency, dropped segments, queue depth and audio/video drift.
5. Save consented transcripts with timestamp ranges; generate lecture notes, glossary, formulas, examples, flashcards and timestamp-grounded Q&A.

### P3 — Product and deployment maturity
1. Validate the deployed API, worker, Redis, database, private object storage and provider configuration.
2. Add monitoring, rate limits, quotas, retention controls and privacy documentation.
3. Test browser/site compatibility and publish a support matrix before broader release.
4. Add regression tests and per-language quality reports before claiming production-grade accuracy.

## 6. Deployment and trust boundaries

- The web client calls the BharatVoice API; the Chrome extension connects to a scoped live-translation WebSocket token.
- Provider API keys remain server-side. The extension token is short-lived and scoped to live translation.
- Document OCR and audio processing involve sending user content to configured external providers after the relevant user action/consent.
- Background video dubbing uses an ARQ worker and shared private object storage when API and worker are separate instances.
- Local container disk is not a shared durable store across independent services.
- Availability depends on deployment configuration, provider credentials, quotas, network access and worker health. Repository code alone does not confirm the public demo has every dependency configured.

## 7. Related technical documents

- [Structured study-notes pipeline and evaluation plan](STRUCTURED_STUDY_NOTES.md)
- [Browser live-translation architecture and limitations](BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md)
- [Chrome extension setup and privacy notes](../extension/chrome/README.md)
- [RAG evaluation harness](../backend/EVALUATION.md)
