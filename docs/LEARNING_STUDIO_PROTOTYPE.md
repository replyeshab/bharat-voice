# BharatVoice Learning Studio — Prototype Scope

## Product direction

BharatVoice is evolving from a multilingual newspaper-accessibility application into a broader multilingual accessibility and learning platform. The existing news workflows remain available. The Learning Studio is a separate education-focused experience built on the current authentication, OCR, storage, translation, retrieval and speech foundations.

## Prototype objective

Demonstrate one complete and reliable learning journey:

1. A learner uploads an educational PDF or scanned notes.
2. BharatVoice extracts readable text using a configured OCR provider.
3. The learner generates one of three study resources in a selected response language:
   - **Quick Revision** — concise concepts, definitions and key formulas.
   - **Detailed Concept Summary** — structured explanations, relationships, assumptions, derivations, formulas and examples.
   - **Exam-Oriented Summary** — high-priority concepts, formula conditions, distinctions and practice questions grounded in the material.
4. The learner asks a question about one or more selected documents.
5. BharatVoice retrieves relevant page-aware passages, answers in the selected language, cites its evidence and retains recent conversation context for follow-up questions.

## Included in the first prototype

- New authenticated `/learn` Learning Studio page.
- PDF and image upload through the existing consent-gated OCR pipeline.
- Up to five processed documents selected for Q&A.
- Three summary styles for one selected document at a time.
- Output language choices currently supported by the conversational model: English, Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia and Punjabi.
- Educational Q&A with follow-up context, page references and claim-to-citation verification.
- Existing lexical BM25 retrieval is reused. The first prototype does not claim vector/embedding retrieval.

## Current technical constraints

- OCR provider must be configured (Google Cloud Vision or Bodhan IndicOCR).
- The Sarvam chat model must be configured for educational summaries and Q&A.
- Summary generation currently accepts up to 72,000 OCR characters per document. Longer material must be split into smaller documents.
- The existing document upload limits remain in force (15 MB and up to 30 PDF pages).
- Cloud OCR and LLM requests may incur third-party usage costs. The UI explicitly requests cloud OCR consent before upload.
- Mathematical notation and formulas are instructed to be preserved, but OCR and generated explanations still require verification against the original source.

## Planned next phases

### Phase 2 — Educational video learning
- Accept uploaded lecture videos.
- Extract audio and produce timestamped transcripts.
- Generate the same three summary styles in the learner's selected language.
- Link summary sections to video timestamps.
- Integrate provider-backed video dubbing as a separate asynchronous job, subject to supported language pairs and cost confirmation.

### Phase 3 — BharatVoice Live
- Translate audio during playback for supported video sources.
- Mute the original speech track and play translated speech in its place.
- Handle latency, buffering, timestamp alignment, pauses and audio synchronization.
- Begin with a limited, validated language pair and supported player sources rather than claiming arbitrary browser-wide audio capture.

## Demo acceptance checklist

- [ ] Upload a real educational PDF in English.
- [ ] Confirm OCR text is readable and page markers are retained.
- [ ] Generate all three summary styles in Bengali.
- [ ] Check formulas, units, definitions and technical terms against the source.
- [ ] Ask at least three questions, including one that is not answered by the source.
- [ ] Confirm page citations point to the retrieved source material.
- [ ] Ask a follow-up without repeating the original context.
- [ ] Confirm the assistant abstains when the selected material does not support an answer.
- [ ] Record a 3–5 minute walkthrough using the working deployment or a local demo environment.
