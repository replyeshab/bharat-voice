# BharatVoice architecture and implementation status

**Status snapshot: 12 December 2026.** This document separates repository code paths from prototypes, deployment dependencies and planned capabilities. Code being present does not prove that the public deployment has its provider credentials, quotas, workers or storage configured.

## System architecture

~~~mermaid
flowchart TB
    USER[Reader / learner]
    WEB[Next.js web app]
    EXT[Experimental Chrome MV3 extension]
    API[FastAPI API]
    OCR[PDF and image extraction]
    NEWS[News extraction and BM25]
    EDU[Structured study summarizer]
    QA[Document Q&A and citation checks]
    LIVE[Live-translation WebSocket]
    WORKER[ARQ background worker]
    VISION[Google Vision / optional Bodhan]
    SARVAM[Sarvam translation, chat and speech]
    DB[(PostgreSQL)]
    REDIS[(Redis)]
    STORE[(Private object storage)]
    USER --> WEB --> API
    USER --> EXT
    EXT <-->|Scoped WebSocket token| LIVE
    API --> OCR --> VISION
    API --> NEWS
    API --> EDU --> SARVAM
    API --> QA --> SARVAM
    API --> LIVE --> SARVAM
    API --> DB
    API --> REDIS
    API --> STORE
    REDIS --> WORKER
    WORKER --> STORE
    WORKER --> SARVAM
~~~

This is a logical architecture view. Optional provider connections are used only when configured.

## Document workflow: implemented foundation

~~~mermaid
flowchart TD
    A[PDF / scan / image] --> B{Text source}
    B -->|Searchable PDF| C[Embedded text layer]
    B -->|Scanned page or image| D[OCR adapter]
    D --> E[Google Vision or optional Bodhan]
    C --> F[Ordered page text]
    E --> F
    F --> G{Workflow}
    G --> H[Translation]
    G --> I[News extraction]
    G --> J[Learning extraction]
    I --> K[News briefs and story Q&A]
    J --> L[Structured study notes]
    F --> M[BM25 document retrieval]
    M --> N[Document-grounded Q&A]
    L --> O[Page provenance]
    N --> O
~~~

The current Learning Studio uses page-aware text chunking, structured extraction/synthesis, and lexical BM25 retrieval. Do not describe current Learning Q&A as dense-vector, hybrid or multimodal RAG.

## Target multimodal document workflow (planned)

~~~mermaid
flowchart TD
    A[Page image / native PDF content] --> B[Layout and region analysis]
    B --> C[Text / heading / table / equation regions]
    B --> D[Figure and diagram regions]
    D --> E[Original crop plus page coordinates]
    D --> F[OCR and visual description]
    C --> G[Text index]
    F --> H[Visual metadata index]
    E --> I[Original figure store]
    G --> J[Hybrid retrieval and reranking]
    H --> J
    J --> K[Text evidence plus original figure crops]
    I --> K
    K --> L[Vision-language grounded synthesis]
    L --> M[Study notes with diagrams inline]
    L --> N[Visual Q&A with page/figure citations]
~~~

The original figure crop and its page coordinates should remain available as evidence. OCR/captions can support retrieval, but visual interpretation should use the source crop, not a generated caption alone.

## Live speech translation: current prototype

~~~mermaid
sequenceDiagram
    participant U as User
    participant E as Chrome extension
    participant A as BharatVoice API
    participant S as Speech recognition
    participant T as Translation
    participant V as Speech synthesis
    U->>E: Start session and consent
    E->>A: Selected-tab audio over authenticated WebSocket
    A->>S: Stream audio
    S-->>A: Partial and finalized transcript
    A->>T: Translate finalized segment
    T-->>A: Translated text
    A->>V: Synthesize segment
    V-->>A: Audio segment
    A-->>E: Text and audio
    E->>U: Sequential translated playback
~~~

This is segment-based near-real-time translation. It waits for finalized speech segments before translation and TTS. It does not currently guarantee word-level synchronization, timestamp alignment, lip-sync or zero delay.

## Implementation status

| Capability | Repository status | Main gap |
|---|---|---|
| PDF/image ingestion | Implemented | More edge-case and layout coverage |
| Google Vision OCR | Implemented | Per-language quality baselines and region/bounding-box persistence |
| Bodhan IndicOCR | Optional integration | Provider-specific evaluation, quotas and operational validation |
| Multilingual translation | Implemented integration | Native-speaker evaluation by language and content type |
| News extraction/accessibility | Implemented workflow | Quality monitoring and broader OCR regression data |
| Structured educational summaries | Prototype | Formula/matrix fidelity, concept coverage and citation evaluation |
| Document Q&A | Implemented prototype; BM25 | Dense retrieval, rank fusion, reranking and multilingual held-out evaluation |
| Uploaded-video dubbing | Implemented asynchronous workflow | Worker reliability, provider failures and quality monitoring |
| Chrome live translation | Experimental segment-based prototype | Browser compatibility, latency instrumentation and playback reliability |
| Diagram extraction and visual Q&A | Planned | Layout-aware regions, original crops, visual retrieval and VLM evidence |
| PPTX/DOCX learning workflows | Planned | Native parsers, embedded media and shared evidence representation |
| Timestamped lecture notes | Planned | Timestamped transcript segments and source-time citations |
| Synchronized live dubbing | Planned | Incremental translation/TTS, media-clock scheduling and drift control |
| Production readiness | Not established by repository inspection | Validate deployment configuration, secrets, quotas, monitoring, storage and end-to-end tests |

There is no honest single completion percentage for the whole platform: features have different maturity levels, and repository code is not deployment verification. The core document/news/learning workflows and video-dubbing code paths exist; multimodal diagrams, timestamped lecture intelligence and synchronized dubbing are not yet complete.

## Prioritized engineering plan

### P0 — Accuracy and reliability
1. Establish a manually labelled benchmark across searchable/scanned PDFs, languages, tables, formulas and matrices.
2. Measure OCR CER/WER, formula exact match, matrix dimensions/entry accuracy, translation adequacy, citation correctness, retrieval quality, latency and cost.
3. Preserve original text, page/region provenance and uncertainty; never silently infer unreadable symbols or entries.
4. Test provider timeouts, malformed responses, retries, duplicate jobs, cancellation and storage failures.

### P1 — Layout-aware and multimodal documents
1. Persist ordered page regions and provider bounding boxes.
2. Store original figure crops and connect them to nearby text and captions.
3. Add dense multilingual retrieval alongside BM25; compare fusion and reranking on the same held-out questions.
4. Use retrieved original crops plus text evidence for visual Q&A and inline diagrams.

### P2 — Video learning and live synchronization
1. Persist consented transcripts with source timestamps.
2. Reuse the study-note pipeline for lecture notes, definitions, formulas and examples.
3. Add timestamp-grounded Q&A and citations.
4. Prototype incremental translation/TTS, sequence IDs, bounded buffers and media-clock-aware playback.
5. Measure end-to-end latency, dropped segments and audio/video drift.

### P3 — Product maturity
1. Validate API, worker, database, Redis and shared private storage in deployment.
2. Add monitoring, quota controls, retention policy and provider failure reporting.
3. Publish a supported-browser/site matrix and per-language quality report.
4. Return to UI/UX improvements after accuracy and reliability gates pass.

## Deployment and trust boundaries

- Provider API keys remain server-side.
- OCR and speech workflows can send user-provided content to configured external providers after the relevant user action and consent.
- Video dubbing requires a running ARQ worker and shared storage when API and worker run on separate instances.
- Local container disk is not shared durable storage across services.
- Provider availability depends on credentials, quotas, network access and provider status.
