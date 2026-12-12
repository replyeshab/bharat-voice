# Student learning implementation plan

## Product target

Build one reliable multilingual study workspace for students. Reuse the current FastAPI, Next.js, PostgreSQL, Redis/ARQ, OCR, Sarvam and Chrome extension foundations. Do not introduce a second document pipeline or a separate assistant for every format.

## P0 — Make the current student workflow coherent

- Center the dashboard and navigation on study notes, PDFs and lectures.
- Keep one Study Workspace for structured summaries, document translation, explanations and grounded Q&A.
- Retain old URLs as redirects to avoid breaking saved links.
- Remove newspaper story/ad extraction and the duplicate editorial Q&A/reader UI.
- Keep OCR providers, language settings, saved translations, private file management and the extension authentication flow.
- Preserve historical Alembic migrations; remove obsolete data only with reversible migrations.

**Done when:** a new user can upload notes, open the new material directly in the Study Workspace, generate a summary, ask a cited question, translate text and return to their library without encountering a separate news-focused experience.

## P1 — Make document learning trustworthy

### OCR and source structure
- Keep original PDF/image sources available for review.
- Preserve page boundaries and source excerpts in all summaries and answers.
- Add region-aware extraction for headings, columns, tables, images and diagrams.
- Evaluate formulas with symbol-sensitive exact match and matrices with dimension and cell-position accuracy.
- Mark uncertain text instead of silently guessing.

### Educational summarization
- Evaluate quick, detailed and exam summaries on a reviewed, multi-language dataset.
- Score key-concept coverage, factual consistency, omission of important caveats, formula preservation and source traceability.
- Use separate extraction and synthesis passes for long material.
- Add document-section selection and per-section summaries without losing the overall document context.

### Conceptual Q&A and explanations
- Preserve the existing BM25 baseline and citation verification.
- Add a held-out labelled question set per subject and language.
- Measure Recall@5, MRR@5, NDCG@5, citation precision and unsupported-claim rate.
- Add dense retrieval, lexical/dense rank fusion and reranking only after comparison against BM25.
- Offer explanation modes such as simple intuition, step-by-step derivation, worked example and exam-oriented explanation, while grounding source claims in cited passages.
- Keep external knowledge disabled by default for document-only questions; abstain when selected evidence is insufficient.

## P1 — Make video a first-class learning source

The browser extension captures an active tab and plays translated speech. The uploaded-video dubbing workflow is asynchronous. The live extension now persists finalized source/translated transcript segments with captured-audio offsets after explicit transcript-storage consent; the Study Workspace can list sessions, show transcripts, generate summaries and ask transcript-grounded questions. Offsets are not exact media-clock timestamps.

### Shared transcript foundation
- [x] Persist transcript segments with a stable session ID, source/target language, audio-relative start/end offsets and sequence order.
- [x] Keep source transcript separate from translated transcript and generated TTS output; raw tab audio/video are not persisted.
- [x] Associate translated text with its source segment; offsets are audio-relative and not yet synchronized to the video media clock.
- [x] Provide session status, user deletion and owner-scoped API access.
- [x] Require explicit audio/transcript-storage consent before starting a persistent live session.
- [ ] Add durable reconnect/resume semantics, retention policy configuration and transcript search across sessions.

### Video study assistant
- [x] Generate quick, detailed and exam-oriented summaries from saved source transcripts.
- [ ] Generate chapter/section notes and key concepts.
- [x] Answer conceptual questions with claim-verified citations to captured-audio offsets.
- [ ] Explain a selected timestamp or spoken concept.
- [ ] Search transcripts alongside uploaded PDFs in one hybrid retrieval index.
- [ ] Provide seek-to-citation actions after media-clock synchronization is implemented.
- Support a combined study session where a student selects both PDF notes and lecture segments.

### Live translated voice-over
- Improve incremental STT-to-translation-to-TTS scheduling and reduce segment latency.
- Replace whole-WAV response chunks with streaming or low-latency TTS where the provider supports it.
- Add buffering and bounded queues with clear lag indicators.
- Synchronize translated playback with the media clock, measure drift and recover gracefully after pause/seek/rate changes.
- Test standard YouTube lecture/watch pages in real Chrome sessions, including pause, seek, playback-speed changes, ads and live streams; then validate coaching platforms. Record restricted/DRM failures and never promise universal site compatibility.

**Done when:** a student can play a supported lecture tab, hear translated speech, save a transcript, generate notes and ask questions whose answers cite video timestamps synchronized to the actual media clock. The current prototype satisfies the save/summary/Q&A workflow but not precise media-clock synchronization.

## P2 — Search beyond the uploaded material

- Add an external search adapter behind an explicit “Search the web” action.
- Keep retrieved external pages separate from user-uploaded source evidence.
- Display source title, publisher/domain, date where available and direct links.
- Label statements as coming from the uploaded document, video transcript or external web source.
- Require citations and abstain when search results are weak or conflicting.
- Do not silently blend web snippets into a document-grounded answer.

## P2 — Rich visual and file support

- Persist bounding boxes/crops for formulas, tables and figures.
- Add diagram/figure extraction and image-aware retrieval.
- Let the assistant explain a selected figure and cite its page and region.
- Add PPTX/DOCX ingestion after PDF and video learning are stable.
- Keep all format adapters emitting the same evidence-unit contract.

## Release discipline

For each milestone:
1. Write failing tests for the behavior and failure cases first.
2. Keep provider credentials and paid usage server-side.
3. Verify ownership on every source, session and export API.
4. Run offline backend and frontend checks.
5. Record real quality results separately from unit-test results.
6. Keep experimental features explicitly labelled until their quality and reliability gates pass.

See [Architecture and current status](ARCHITECTURE_AND_STATUS.md), [learning accuracy benchmark](ACCURACY_BENCHMARK.md), [browser live-translation architecture](BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md) and [production-readiness runbook](PRODUCTION_READINESS.md).
