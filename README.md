# BharatVoice

**Knowledge, in your language.** BharatVoice is an AI-powered multilingual learning and accessibility platform that transforms PDFs, scanned notes, images and educational material into searchable, translated learning resources. It combines OCR, structured summarization, source-grounded Q&A, and experimental browser-based live speech translation. The platform is evolving toward multimodal retrieval that connects explanations with the original diagrams and figures in a learner's documents.

## Live demo

**[Open the BharatVoice live demo](https://bharat-voice-sigma.vercel.app/)**


## Architecture and project status

The architecture, implementation status, component-level diagrams, and prioritized future-work roadmap are documented here:

**[Read the architecture and project-status report](docs/ARCHITECTURE_AND_STATUS.md)**

It includes separate diagrams for the current document pipeline, planned multimodal/diagram retrieval, the existing segment-based live-translation prototype, and the target timestamp-aware streaming architecture. Implemented features and planned work are explicitly distinguished; repository code does not by itself verify production deployment.

## Learning Studio prototype

The repository includes an education-focused Learning Studio alongside the original newspaper-accessibility workflows.

- Upload an educational PDF or scanned notes using the existing consent-gated OCR pipeline.
- Translate the extracted document text into a selected supported language.
- Generate **Quick Revision**, **Detailed Concept Summary**, or **Exam-Oriented Summary** in the learner's selected response language.
- Structured note extraction retains page provenance, definitions, formula expressions and conditions, processes, worked examples, tables, and extraction uncertainties. See [the study-notes pipeline and evaluation plan](docs/STRUCTURED_STUDY_NOTES.md).
- Ask questions about up to five selected documents and continue with contextual follow-ups.
- Answers are grounded in retrieved OCR passages, include page references, and pass through the existing claim-to-citation verification step.
- Learning Q&A reuses the page-aware lexical BM25 retrieval; this first prototype does not claim vector/embedding retrieval.
- Educational summaries process up to 72,000 OCR characters per document. Document upload supports PDF and image inputs, up to 15 MB and 30 PDF pages, subject to the configured OCR provider.
- Summary and Q&A response languages currently include English, Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia and Punjabi.

### Uploaded video dubbing

- Upload an educational video (MP4, MOV, MKV, WebM, AVI, FLV or WMV) up to 100 MB.
- Choose a supported source and target language; the provider produces a dubbed MP4 and an optional SRT subtitle export.
- Video processing runs asynchronously through ARQ and stores source and result files in the configured private storage backend.
- Sarvam Dubbing supports English, Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu as source/target languages.
- Dubbing uses a paid third-party provider. The interface requires cost acknowledgement before a job is queued; actual pricing depends on the user's provider plan.

**Not yet implemented:** educational video summaries and video-grounded Q&A with timestamp references. Uploaded-video dubbing is a separate asynchronous workflow and is not the same as translating a video while it plays. Browser-tab live speech translation is available as an experimental Chrome extension described below.

### Configuration and deployment

- Configure the Sarvam chat model for educational summaries, document translation and Q&A.
- Configure Google Cloud Vision or Bodhan IndicOCR for new document uploads.
- Configure `SARVAM_API_KEY` for translation, chat and video dubbing.
- Run the API service and a dedicated ARQ background worker. For a Render Background Worker, use Docker context `backend`, Dockerfile `worker.Dockerfile`, and the same database, Redis, storage and Sarvam environment variables as the API service.
- Configure S3-compatible private storage when the API and worker run as separate instances. Local disk is not shared between separate containers and may be ephemeral.

Provider requests can incur third-party charges. The availability of a capability depends on valid credentials, provider quotas, network access and a running worker; code present in this branch does not mean the existing public deployment already has these services configured.

Use the deployed app to explore the workspace, scan a newspaper, review extracted stories and advertisements, translate supported content, try voice features and ask questions about a completed upload. Some actions depend on the backend being online and on provider keys, account quotas and third-party service availability; a feature in the codebase is not a guarantee that every provider is configured or available on every deployment.

## Chrome live translation extension (experimental)

The repository includes an experimental Chrome Manifest V3 extension for translating speech from a user-selected browser tab while the video continues to play.

- Captures the active tab only after the user starts the session.
- Streams mono 16 kHz PCM audio through the authenticated BharatVoice WebSocket relay.
- Uses Sarvam Saaras v4 real-time transcription, translation, and Bulbul speech synthesis.
- Mutes the original captured speech and plays translated speech through the browser audio output.
- Keeps the capture session alive after the extension popup closes; stopping the session restores original tab audio.
- Uses a five-minute extension-scoped token. The Sarvam API key remains server-side.

This is a developer prototype, not a Chrome Web Store release. It currently targets Chrome/Chromium 116+ and supported tab media. Some DRM-protected sites may block or limit audio capture. It does not yet provide timestamp-accurate synchronization, video note summaries, or a Firefox/Safari implementation.

Setup and limitations: [extension/chrome/README.md](extension/chrome/README.md) and [browser live translation architecture](docs/BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md).

## How it works

1. Upload a newspaper, poster, signboard or photo.
2. Choose the OCR task: dense document text or scene text.
3. After OCR finishes, the AI News Desk automatically separates genuine stories, advertisements and page clutter.
4. Read short story briefs in your preferred language; inspect the separate ad directory and translate any full advertisement on demand.
5. Listen to a selected news narration, full article or translated ad using server-generated speech where supported.

> **Accuracy note:** OCR and machine translation can make mistakes. No system can guarantee zero errors on every photograph, print style, dialect or language. Verify people, place names, dates, numbers, prices and other important facts against the source before sharing or acting on the result.

## OCR: Google Vision and optional Bodhan IndicOCR

Bharat Voice supports Google Cloud Vision for document and scene OCR, plus **Bodhan IndicOCR** as an optional metered document-layout provider. The scanner lets the user select a configured provider; Bodhan processes one page image per API request and returns reading-ordered Markdown/layout.

| OCR task | Google feature | Use it for |
|---|---|---|
| Document OCR | `DOCUMENT_TEXT_DETECTION` | Dense newspaper pages, columns, printed forms, tables and document-like photos |
| Scene OCR | `TEXT_DETECTION` | Posters, shop signs, street signs, labels and other text in photographs |

Google describes `DOCUMENT_TEXT_DETECTION` as optimized for dense text and document structure (pages, blocks, paragraphs, words and symbols). `TEXT_DETECTION` is intended for text in general images such as street signs and returns text annotations with word bounding boxes.

### Document processing

- Searchable PDFs use their existing embedded text layer when it contains usable text. This is direct text extraction, not an alternate OCR engine.
- Scanned PDF pages are rendered at higher resolution and sent to Google Vision using `DOCUMENT_TEXT_DETECTION`; if Vision returns no readable text, one contrast/sharpened retry is attempted. Quota, authentication and network errors are not retried.
- Bodhan IndicOCR can be selected for printed document OCR; PDFs are rendered page-by-page and sent to its hosted layout-aware model.
- OCR page order is retained in the resulting text.
- The upload endpoint currently limits PDFs to 30 pages and all uploads to 15 MB.
- Images are EXIF-oriented, normalized and bounded by a pixel safety limit before being sent to Vision.
- Scene OCR accepts PNG, JPEG and WEBP photographs. Use Document OCR for PDFs and newspaper-like pages.

### Language coverage and limitations

Provider support is checked separately in the language registry and scanner. A language is selectable only when the chosen provider lists it; it still needs real-world evaluation.

**Google Cloud Vision (configured through `GOOGLE_CLOUD_VISION_API_KEY`)**

- The project's regular Google Vision OCR map includes English, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Nepali, Punjabi, Tamil and Telugu.
- Assamese, Odia, Sanskrit and Urdu are included as experimental Google Vision options in the project registry. Treat results as provisional and validate them with representative local print.
- Khasi (`kha`) is mapped to Google's general Latin recognition path. This is not a Khasi-specific model and may misread Khasi words, spelling conventions and names.
- Gondi, Mundari, Garo, Kokborok, Bodo, Santali and Manipuri are not listed in this project's Google Vision OCR map. The project does not claim dedicated Google OCR support for them.

**Bodhan IndicOCR (optional, hosted and metered; requires `BODHAN_API_KEY`)**

- The current project integration exposes English and these language codes: Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu and Urdu.
- This adds document OCR coverage for Bodo, Manipuri and Santali when Bodhan is configured. Bodhan is document OCR only; scene OCR remains on Google Vision.
- It does not list Gondi, Mundari, Khasi, Garo or Kokborok. Note that the provider code `kok` in this project means **Konkani**, not Kokborok; Kokborok is represented as `trp` in the language registry and is not in the Bodhan OCR allowlist.
- Bodhan sends page images to its hosted service. It is not a local/offline OCR engine, and usage is metered. Check the provider dashboard for current pricing and any account credit; the project does not promise a free tier or a fixed starter credit.

**Important distinctions**

- A script-compatible recognizer is only a starting point. Devanagari OCR does not automatically become Gondi or Mundari OCR; Latin-script OCR does not automatically become Khasi or Garo OCR; Bengali-script support does not automatically become Kokborok OCR.
- Speech recognition via SraVaani is an audio capability. It does not perform newspaper OCR or translate recognized text into another language.
- **PaddleOCR PP-OCRv5 is not installed or integrated in the current backend.** It is a possible open-source baseline to benchmark locally, not a working provider in the scanner today. Its general script models must not be advertised as dedicated Gondi, Mundari, Khasi, Garo or Kokborok OCR.

Selecting a related script or language hint does not make an unsupported language model-supported. For the five focus languages, the current state is summarised in the speech coverage section below.

### Google Cloud configuration

1. Enable Cloud Vision API in the Google Cloud project that owns the key.
2. Attach an active billing account and set budget alerts/quotas.
3. Create an API key restricted to Cloud Vision API.
4. Add the key to the backend host as `GOOGLE_CLOUD_VISION_API_KEY`.
5. Keep the key on the backend only. Never place it in frontend code or a `NEXT_PUBLIC_` variable.

To enable Bodhan IndicOCR, create an API key at the [Bodhan AI Developer Console](https://console.bodhan.ai/) and add `BODHAN_API_KEY` to the backend environment. Bodhan is optional and metered; check its dashboard for current pricing and account-credit terms rather than assuming that a free trial is available. The scanner requests explicit cloud-processing consent before sending a file to either provider.

## Translation

The backend integrates **Sarvam Translate** in formal mode. The application's translation map covers 22 Indian languages plus English, including Bengali, Hindi, Assamese, Odia, Tamil, Telugu, Gujarati, Kannada, Malayalam, Marathi, Punjabi, Bodo, Santali, Dogri, Konkani, Kashmiri, Maithili, Manipuri, Nepali, Sanskrit, Sindhi and Urdu.

The Reader lets users select source and target language separately. Long passages are split into bounded provider requests. The source and target must differ.

Gondi, Mundari, Khasi, Garo and Kokborok are not included in the current Sarvam Translate integration. Their automatic text translation and speech-to-translation are not supported. SraVaani can produce an experimental transcript for Gondi, Garo and Kokborok, but the app cannot translate those transcripts through the current Sarvam translation map.

Machine translation may miss dialect, idioms, names and context. Compare names, places, dates and figures with the source text.

## AI newspaper companion

The Voice Edition includes document-grounded, multi-turn Q&A powered by **Sarvam-105B Conversations** (\`sarvam-105b-conversations\`).

- Users select up to five of their completed uploads and ask typed questions or send a question captured by the voice input flow. Multi-file intake accepts up to five PDFs per batch; each selected document has its own inclusive page range.
- OCR text is split into page-aware paragraph chunks. Two-pass BM25 retrieval ranks passages across the selected files, then expands the second pass with rare terms from the strongest passages to help with follow-up and multi-hop questions.
- When the question language differs from selected documents' source languages, BharatVoice can translate the question into each supported source language before retrieval. Translated queries are search hints, not answer evidence.
- Users can enable direct voice-question mode: the next Saaras transcript is sent to the selected newspaper automatically. Answer language is selected separately from spoken input language.
- Answers are instructed to use only the retrieved excerpts, preserve attribution, distinguish reported claims from facts, and cite passages as \`[S1]\`, \`[S2]\`, etc.
- The backend validates citation IDs, then runs a second model pass that checks each answer sentence against the cited excerpts. Unsupported sentences are removed; if no sentence can be verified, BharatVoice abstains.
- The UI displays the cited excerpt, document name and OCR page. Page ranges are checked against each selected document before retrieval.
- Short conversation history is passed for follow-up questions, but the newest newspaper evidence remains the source of truth.
- Answers can be read aloud with the configured Bulbul v3 server voice.

Retrieval remains lexical BM25 with a second term-expansion pass; it is not vector or embedding-based semantic search. It works best when the question shares useful terms with the newspaper text. It does not search the live web or external news sources, and it cannot guarantee that OCR itself was correct. The second model check improves claim-to-citation discipline but is not independent editorial review. Citations locate retrieved OCR excerpts; they do not certify the OCR or reporting as true. Q&A responses are enabled for English, Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia and Punjabi. Language-specific speech availability is a separate capability.

## AI News Desk: news stories and advertisements

When a document's OCR status becomes `completed`, the Reader automatically calls the authenticated `POST /ai/extract-news` endpoint. The endpoint invokes Sarvam `sarvam-105b` with JSON mode and runs a two-stage editorial workflow:

1. **Segment-level classification:** each OCR segment is analysed for both genuine news stories and advertisements. The model is explicitly instructed not to mix the two.
2. **News extraction:** stories receive a headline, section, cleaned article text, short summary, spoken narration, key points, names, places, dates and figures.
3. **Ad extraction:** advertisements remain in a separate directory. Each ad receives a type, advertiser/company name when visible, product/service, offer, a one-sentence description, OCR-visible phone/email/website/address fields and a source excerpt. Contact fields, advertiser names, offers and product/service strings are only retained when their text can be matched against the OCR source. An email domain is not automatically treated as a separately printed website.
4. **Story consolidation:** a second LLM pass removes duplicate story candidates and joins fragments only when they clearly refer to the same event. Advertisements are not converted into stories.
5. **Preferred-language brief:** the headline, short summary, key points and narration are translated into the user's saved preferred language and cached with the document. The original source text remains available. Full story translations and full advertisement translations are requested separately by the user.
6. **Story-first Reader:** the Reader displays news cards, then a separate advertisement count and concise ad directory. Each ad can be translated and read aloud individually. The raw OCR, including all page text, remains available in a collapsed source-review section.

A story or ad candidate must contain a quotation that appears in its original OCR segment after Unicode and whitespace normalization. Contact details are checked separately against OCR. These checks prevent unsupported fields from being displayed, but they cannot prove that OCR itself is correct or that the advertisement/story is legitimate.

The extraction and preferred-language brief are cached in the document's `news_stories` JSON field. The pipeline is capped at eight text segments to control provider cost; one pass uses up to one model call per segment plus one story-consolidation call and, when needed, one preferred-language translation call. Reopening a document reuses the cache. Explicitly rerunning the editorial analysis makes new model calls. Older story-only caches are invalidated by the current schema version so advertisements are extracted too.

This is an LLM editorial assistant, not a perfect ad detector or a trained news-verification system. It can miss small stories, misclassify advertorials, split columns incorrectly or misunderstand damaged OCR. An OCR-matched quotation is traceability to the scanned text, not independent verification of the publication's claims. Always check important names, dates, numbers and contact details against the original page. Build a manually labelled evaluation set before claiming accuracy or completeness.

## More useful newspaper briefs

The Reader's **Create news brief** action summarizes the original OCR text, not its translation. The LLM brief uses four structured sections:

- **IN SHORT** — the central event, main actors and reported outcome.
- **KEY DETAILS** — concrete facts, dates, quantities, decisions and reported consequences.
- **NAMES, PLACES & NUMBERS** — important entities and figures.
- **WHAT REMAINS UNCLEAR** — material uncertainties left unresolved by the article.

For OCR text longer than one model prompt, the summarizer uses a map/reduce pass: it extracts a factual ledger from each article segment, then synthesizes one brief from those ledgers so the later part of the article is not silently dropped. The prompt emphasizes exact names, dates, figures, attribution and uncertainty, and forbids guessing damaged OCR or adding outside background.

When Sarvam is not configured or the model call fails, the endpoint returns a visibly labeled extractive fallback. That fallback is intentionally simpler and should not be mistaken for the enhanced LLM brief.

## Voice assistant, cross-language translation and read-aloud

BharatVoice has two speech workflows:

### 1. Bidirectional speech translation

- Choose a spoken source language manually or use automatic language detection.
- Choose **Automatic**, **Sarvam Saaras v4**, or **SraVaani 1.0 (ARTPARK-IISc)** as the speech-recognition engine. Automatic mode tries Saaras first and falls back to SraVaani when Saaras fails or cannot identify a language. The optional Google Gemini backend adapter is not needed for the default no-GCP experience.
- Choose a different destination language. The source and destination can be any pair exposed by Sarvam Translate, including **English ↔ Indian languages** and **Indian language ↔ Indian language** (for example, English → Assamese, Manipuri → Bengali, or Tamil → Hindi).
- BharatVoice can recognise the recording with Sarvam Saaras v4 or the official ARTPARK-IISc SraVaani Space hosted on Hugging Face. SraVaani adds recognition for Gondi, Garo and Kokborok; the Space is a shared public demo, so it may sleep, queue or rate-limit requests. The 900 MB model is not downloaded onto the free Render backend. Recognized text is translated only when Sarvam Translate supports the detected source language and requested target.
- The source transcript and translated output are shown separately. Identity translation is rejected.
- Translation support does not imply speech-output support: playback uses Bulbul v3 first, then Bodhan Indic-Speak if configured for the selected language, and finally an installed browser/device voice when available.

### 2. Ask a newspaper by voice

- Select a completed newspaper and ask a question using the microphone.
- The **Spoken question language** and **Answer language** are independent controls.
- When the spoken question and newspaper use different supported languages, BharatVoice translates the question into the newspaper's language for retrieval. The assistant answers in the separately selected answer language.
- Answers use retrieved OCR passages, citation validation and page references where available.

### Speech providers and regional-language coverage

Speech recognition (ASR), machine translation (MT) and text-to-speech (TTS) are separate model capabilities. A language being available in one column does not imply that it is available in the others.

- **Sarvam Saaras v4 (ASR):** the configured language map covers English and the 22 scheduled Indian languages used by the current Sarvam integration, including Assamese, Bodo, Manipuri and Santali. It requires `SARVAM_API_KEY` and provider access.
- **ARTPARK-IISc SraVaani 1.0 (ASR):** BharatVoice calls the official [hosted Hugging Face Space](https://huggingface.co/spaces/ARTPARK-IISc/SraVaani-Multilingual-ASR) through `gradio_client`; the approximately 900 MB checkpoint is not downloaded onto the free Render backend. The integration exposes Gondi (`gon`), Garo (`grt`) and Kokborok (`trp`) in addition to the listed scheduled-language set. This is an experimental shared public service: it can sleep, queue, rate-limit or become unavailable, and accuracy must be checked with fluent speakers. It is ASR only—not OCR, translation or TTS.
- **Automatic ASR mode:** tries Saaras first. When Saaras fails or cannot return a reliable language label, the backend can try the optional Google Gemini route only when its Google Cloud project is configured, and then SraVaani. The explicit SraVaani option uses the hosted Space directly. The optional Gemini path is not required for the default no-Google-Cloud workflow.
- **Sarvam Translate (MT):** the application mapping covers English and the 22 scheduled Indian languages, including Assamese, Bodo, Manipuri and Santali. Speech-to-translation uses an ASR transcript followed by Sarvam Translate; therefore it is limited by both the ASR result and the Sarvam translation map.
- **Sarvam Bulbul v3 (TTS):** server-generated speech is integrated for 11 languages: English, Bengali, Hindi, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu.
- **Optional Bodhan Indic-Speak (TTS):** the project has a fallback adapter for Bodhan's broader listed language set. It is called only when `BODHAN_API_KEY` is configured; usage is metered. Bodo, Dogri, Konkani, Kashmiri, Maithili, Manipuri, Nepali, Sanskrit, Santali and Sindhi are marked preview quality in the current project registry. Preview availability is not a production-quality guarantee. Verify current pricing and provider status before enabling it.
- **Browser/device speech fallback:** when server TTS cannot serve a language, the frontend attempts a matching voice installed in the user's browser or operating system. This depends on the device and installed voice catalogue; it is not a BharatVoice-hosted neural voice and may be unavailable or less natural.

### Status of the five focus languages

| Focus language | Newspaper OCR | Speech recognition | Text / speech translation | Server-generated voice |
|---|---|---|---|---|
| **Gondi** | Not supported by the configured Google Vision/Bodhan language maps | SraVaani experimental | Not integrated | No configured provider lists Gondi TTS |
| **Mundari** | Not supported by the configured Google Vision/Bodhan language maps | No integrated validated ASR route | Not integrated | No configured provider lists Mundari TTS |
| **Khasi** | Google Vision Latin-model mapping only; lower-confidence, not Khasi-finetuned | No integrated validated ASR route | Not integrated | No configured provider lists Khasi TTS |
| **Garo** | Not supported by the configured Google Vision/Bodhan language maps | SraVaani experimental | Not integrated | No configured provider lists Garo TTS |
| **Kokborok** | Not supported by the configured Google Vision/Bodhan language maps | SraVaani experimental | Not integrated | No configured provider lists Kokborok TTS |

The browser may still have a device voice for a language, but that cannot be assumed. In particular, Gondi/Garo/Kokborok recognition does not make those languages translatable or speakable in the app. Mundari and Khasi need separate ASR research as well as OCR, translation and TTS work.

### What the current models do not solve yet

- **Script and orthography variation:** language communities may use more than one script or spelling convention. A generic script recognizer can produce plausible-looking but linguistically wrong text, especially for names, dialect words and uncommon letter combinations.
- **Insufficient public, high-quality training/evaluation data:** low-resource OCR, ASR, translation and TTS need consented examples and native-speaker transcripts/recordings. Without ground truth, model quality cannot be measured reliably or improved safely.
- **Layout and print variation:** newspaper columns, small fonts, halftone photos, skew, glare, old paper, mixed scripts and low-resolution scans can break reading order or cause text omissions. Contrast enhancement helps some pages but cannot restore missing detail.
- **Model coverage gaps:** the current hosted providers focus on listed languages and do not expose dedicated Gondi, Mundari, Khasi, Garo or Kokborok models across all four tasks. We should not treat a model's script support or ASR coverage as evidence of OCR, translation or TTS support.
- **External-service dependence:** Google Vision, Sarvam and Bodhan require provider credentials and may consume credits. SraVaani uses a shared hosted Space whose queue and availability are outside BharatVoice's control. Provider failure can interrupt a feature even when the application code is working.

### How these gaps can be addressed

1. **Build community-reviewed datasets:** collect licensed newspaper scans, posters and audio with consent; obtain line-level OCR transcripts, verbatim speech transcripts and bilingual translations from fluent speakers. Record script, dialect, region and orthography for each sample.
2. **Benchmark before claiming support:** report OCR character error rate (CER), word error rate (WER), page/column reading order and critical-field accuracy; report ASR WER by language and recording condition; have native speakers rate translation meaning and TTS pronunciation/naturalness.
3. **Evaluate open models safely:** benchmark PaddleOCR and other open OCR candidates locally on the actual scripts and print materials. PaddleOCR is not currently a dependency or deployed provider. Only integrate it if it improves measured results and can run within the memory/CPU budget of a separate worker.
4. **Fine-tune or commission language-specific models:** use script-aware OCR recognition, low-resource ASR and translation approaches with community partners. TTS needs a licensed, speaker-consented voice dataset and a suitable multilingual or language-specific synthesis model.
5. **Keep a human correction loop:** let readers fix OCR output, retain source-page references and—where legally and ethically permitted—use corrections as reviewed evaluation data rather than silently treating user edits as verified labels.
6. **Keep provider fallbacks explicit:** expose whether the result came from Google Vision, Bodhan, Sarvam, SraVaani or a browser voice; retain clear warnings for experimental and preview outputs.

Sarvam services require `SARVAM_API_KEY`, provider access and sufficient credits.

## Technology

| Area | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Framer Motion |
| Backend | Python 3.12, FastAPI, Pydantic 2 |
| Database | PostgreSQL, SQLAlchemy async, Alembic |
| Background infrastructure | Redis and ARQ worker code; the hosted upload endpoint currently runs OCR inline |
| OCR | Google Cloud Vision; optional Bodhan IndicOCR; PyMuPDF; Pillow scan enhancement |
| Translation | Sarvam Translate |
| Speech recognition | Sarvam Saaras v4; ARTPARK-IISc SraVaani via Hugging Face Space; optional Google Gemini |
| Text-to-speech | Sarvam Bulbul v3; optional Bodhan Indic-Speak; device/browser voice where available |
| Hosting | Frontend on Vercel; backend on Render or another Python host |

## Run locally

### Prerequisites

- Python 3.12
- Node.js 20.9+ (Node.js 22 LTS recommended)
- PostgreSQL
- Google Cloud Vision API key for Google OCR (optional when Bodhan is configured)
- Sarvam API key for translation and Saaras/Bulbul speech
- Optional Bodhan API key for hosted IndicOCR and Indic-Speak (metered; check current provider terms)

### Backend

From the repository root:

    cd backend
    python -m venv .venv
    # Windows PowerShell: .venv\Scripts\Activate.ps1
    # macOS/Linux: source .venv/bin/activate
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

Create a backend `.env` file:

    APP_ENV=development
    SECRET_KEY=replace-with-a-random-secret-of-at-least-32-characters
    DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB_NAME
    REDIS_URL=redis://localhost:6379/0
    CORS_ORIGINS=http://localhost:3000
    ALLOWED_HOSTS=localhost,127.0.0.1
    GOOGLE_CLOUD_VISION_API_KEY=your_google_vision_key
    # Optional: Bodhan IndicOCR / Indic-Speak (hosted, metered)
    # BODHAN_API_KEY=your_bodhan_api_key
    BODHAN_API_BASE_URL=https://api.bodhan.ai/v1
    BODHAN_TTS_VOICE=auto
    SRAVAANI_SPACE_ID=ARTPARK-IISc/SraVaani-Multilingual-ASR
    HUGGINGFACE_TOKEN=optional_free_huggingface_token
    SARVAM_API_KEY=your_sarvam_key
    SARVAM_CHAT_MODEL=sarvam-105b
    SARVAM_CONVERSATION_MODEL=sarvam-105b-conversations
    SARVAM_API_BASE_URL=https://api.sarvam.ai
    STORAGE_BACKEND=local
    LOCAL_STORAGE_PATH=./var/uploads
    RESEND_API_KEY=re_your_resend_api_key
    RESET_EMAIL_FROM=Bharat Voice <auth@your-verified-domain.com>
    FRONTEND_URL=http://localhost:3000

Never commit real keys. Use your backend host's secret/environment-variable store in deployment. SraVaani uses the public ARTPARK-IISc Hugging Face Space by default and does not require Google OAuth credentials. `HUGGINGFACE_TOKEN` is optional. Bodhan OCR and TTS are optional hosted, metered APIs: leave `BODHAN_API_KEY` unset when you do not want to use Bodhan. Check the Bodhan console for current pricing and account-credit terms. Google Gemini requires separate Vertex AI credentials; the default voice workflow does not depend on it.

Apply migrations and start the API:

    alembic upgrade head
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

### Frontend

In another terminal:

    cd frontend
    npm install
    npm run dev

Open `http://localhost:3000`. The frontend uses same-origin `/api/v1` requests; `frontend/next.config.ts` forwards them to the backend. Configure the backend rewrite target for local development.

Useful frontend checks:

    npm run typecheck
    npm run lint
    npm run build

## Tests

From `backend/`:

    python -m pytest -q tests

The GitHub Actions backend workflow runs the regression suite. Tests cover Google Vision response parsing, scene and document OCR requests, searchable/scanned PDFs, page ordering and selection, language coverage, chunked WAV generation, cross-document BM25 retrieval, Q&A citation and claim checks, Bulbul configuration errors, multi-pass news summarization, story/ad separation, source-quote verification, and advertiser/contact-detail verification.

Passing unit tests verifies the code paths and mocked provider responses. It does **not** certify real-world OCR accuracy, semantic-retrieval recall, factual completeness of every generated brief, or answer quality on every newspaper, camera, font or language. That requires a benchmark set of real images with human-transcribed ground truth and metrics such as character error rate (CER) and word error rate (WER).

## Upload guidance

1. Prefer the original full-resolution PDF or photo over a screenshot or compressed preview.
2. Keep the newspaper page flat and upright. Avoid glare, shadows and motion blur.
3. Use **Document OCR** for newspaper pages and dense printed layouts.
4. Use **Scene OCR** for posters, signboards, shop fronts and labels in photographs.
5. Select the language printed in the image, then review and edit the original OCR text before translating.
6. Check proper nouns, dates, numbers and prices carefully.

The Reader's original text box is editable to make this correction step practical.

## Deployment

- Deploy the frontend from `frontend/` to Vercel.
- Deploy the backend from `backend/` to Render or another Python host.
- For password recovery, create a free Resend account, verify a domain you control in Resend, create an API key, then set `RESEND_API_KEY`, `RESET_EMAIL_FROM` (an address on that verified domain), and `FRONTEND_URL` (the actual public Vercel URL, or your custom frontend domain) in Render. The reset sender is not the Google Cloud Vision key. Resend's current Free plan allows 3,000 emails/month, 100/day and 1 custom sending domain; that is enough for a small hackathon demo, subject to its domain-verification requirements.
- Add `GOOGLE_CLOUD_VISION_API_KEY` and `SARVAM_API_KEY` to the backend environment. Google Vision enables its listed OCR languages; Sarvam enables translation, Saaras speech recognition, Bulbul speech synthesis and the AI newspaper features. SraVaani uses the public hosted Space by default and requires no Google Cloud authentication. Bodhan OCR/TTS are optional metered services: set `BODHAN_API_KEY` only when you intend to use them, and check the provider console for current pricing/credit terms. `SRAVAANI_SPACE_ID` can override the Space; `HUGGINGFACE_TOKEN` is optional.
- The backend startup command runs Alembic migrations; ensure the new `0006_google_vision_ocr_mode` migration is applied.
- Check `GET /health`, `GET /ready` and `GET /api/v1/languages` after deployment.

**OCR coverage and quality:** Google Vision uses `DOCUMENT_TEXT_DETECTION` for newspaper pages and `TEXT_DETECTION` for scene photos; it reuses searchable PDF text layers, renders scanned PDF pages at high resolution, and retries once with a contrast/sharpened scan only when no text is found. Bodhan IndicOCR is an optional hosted document/layout alternative already integrated for its listed language set, including Bodo, Manipuri and Santali; it requires `BODHAN_API_KEY` and is metered. For a page on which Bodhan returns no text, BharatVoice now makes one additional request using a grayscale/autocontrast/sharpened variant; this can consume one extra OCR call for that page. Quota, billing, authentication and network failures are not retried. Neither Google Vision nor Bodhan lists Gondi, Mundari, Garo or Kokborok as a dedicated OCR language model. Khasi is currently mapped to Google's general Latin OCR path and should be treated as lower-confidence, not Khasi-finetuned. PaddleOCR PP-OCRv5 is not installed or integrated; it is only a candidate for local evaluation. Do not equate script compatibility with language-level accuracy. Benchmark every provider against human-transcribed scans and report character error rate (CER), word error rate (WER), layout/reading-order quality, and errors in dates, names and numbers.
 
**Operational limitation:** the current `/documents` endpoint creates a job record but executes OCR inline in the API request. For production or higher traffic, move Google Vision/Bodhan calls to the existing Redis/ARQ worker path, add provider timeout/retry monitoring, and track page-level OCR metadata and cost.

## Roadmap

- Build and publish a community-reviewed benchmark for each focus language and the scripts actually used in newspapers and public notices. Include Gondi scripts, Mundari orthographies, Khasi/Garo Latin text, and Kokborok Latin/Bengali materials where available.
- Evaluate PaddleOCR PP-OCRv5 and other open-source OCR engines locally; integrate only a tested model that improves CER, reading order and critical-field accuracy without exceeding the deployment memory budget.
- Add dedicated OCR research for Gondi, Mundari, Garo and Kokborok, and improve Khasi beyond generic Latin mapping. Include script identification, skew/perspective correction, de-speckling and region-aware OCR.
- Add a reviewed human correction workflow and preserve page, block, line and word coordinates/confidence where providers return them.
- Find or train licensed low-resource ASR models for Mundari and Khasi; evaluate SraVaani recordings for Gondi, Garo and Kokborok with fluent speakers before describing those routes as reliable.
- Build translation datasets and evaluate community-reviewed translation models for Gondi, Mundari, Khasi, Garo and Kokborok. Keep translation disabled until meaning, names and dialect handling meet an agreed threshold.
- Develop ethical TTS datasets with informed speaker consent for languages that lack a suitable server voice. Evaluate pronunciation, prosody, intelligibility and dialect representation with native speakers.
- Move OCR processing from the synchronous `/documents` request into the existing Redis/ARQ worker path; add job retries, provider health checks, per-page usage/cost tracking and visible failure recovery.
- Add provider status/quality badges in the UI so users can distinguish production-listed, experimental, preview, mapped and unavailable capabilities.
- Evaluate hybrid or semantic retrieval after building a document-grounded Q&A benchmark; compare answer quality, multi-hop recall and abstention without weakening source citations and claim checks.

## Provider references

- [Google Cloud Vision OCR guide](https://docs.cloud.google.com/vision/docs/ocr)
- [Google Vision feature list](https://docs.cloud.google.com/vision/docs/features-list)
- [Google Vision full-text annotations](https://docs.cloud.google.com/vision/docs/fulltext-annotations)
- [Google Vision language support](https://docs.cloud.google.com/vision/docs/languages)
- [Bodhan IndicOCR API documentation](https://docs.bodhan.ai/api-reference/indic-ocr)
- [Bodhan Indic-Speak API documentation](https://docs.bodhan.ai/api-reference/text-to-speech)
- [Bodhan developer console](https://console.bodhan.ai/)
- [SraVaani 1.0 model card (ARTPARK-IISc)](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0)
- [Official SraVaani hosted demo](https://huggingface.co/spaces/ARTPARK-IISc/SraVaani-Multilingual-ASR)
- [Hugging Face Spaces as API endpoints](https://huggingface.co/docs/hub/spaces-api-endpoints)
- [Project Vaani SraVaani model overview](https://vaani.iisc.ac.in/models/sravaani)
- [Gemini audio understanding](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/audio-understanding)
- [Google Gemini language support](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/google-models)
- [Sarvam Translate and speech model coverage](https://docs.sarvam.ai/api/getting-started/models)
- [Sarvam Bulbul v3 best practices and language-specific speakers](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/bulbul-v3-best-practices)
- [Sarvam Bulbul supported languages](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/how-to/set-the-language)

---

BharatVoice is a prototype focused on making regional news more accessible while being explicit about provider coverage, quality limitations and the need for human review.

## RAG evaluation and tests

The backend includes an offline RAG evaluation harness and unit tests. See [`backend/EVALUATION.md`](backend/EVALUATION.md) for the JSONL benchmark schema, test command, and protocol. It reports Precision@5, Recall@5, MRR@5, NDCG@5, measured retrieval latency, and separately aggregates only human-reviewed faithfulness, answer-relevance, and citation-support labels. OCR, translation, and speech quality require their own evaluation sets and are not represented by these RAG scores.
