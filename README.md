# Bharat Voice

**News, in your language.** BharatVoice is an AI-powered multilingual news-accessibility platform that turns newspaper images, PDFs and text in the world around us into searchable, editable content, translated stories, clear summaries and speech. Readers can ask questions grounded in a selected newspaper and speak in one language while receiving an answer in another, where the configured language services support that pair.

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

The Google Vision and Bodhan capability maps are shown independently in the scanner. Bodhan IndicOCR lists English and the 22 scheduled Indian languages; this includes Manipuri, Bodo and Santali, but does not establish support for non-scheduled tribal languages such as Gondi, Garo or Kokborok:

- **Listed for OCR:** English, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Nepali, Punjabi, Tamil and Telugu.
- **Experimental in the current project registry:** Assamese, Odia, Sanskrit and Urdu. Test these carefully with real samples.
- **Mapped:** Khasi is mapped to a general Latin recognition model. This is not a Khasi-finetuned recognizer and should be treated as lower-confidence.
- **Bodhan IndicOCR:** the model card lists English plus the 22 scheduled Indian languages. It includes Manipuri, Bodo and Santali, but not Gondi, Mundari, Khasi, Garo or Kokborok.
- **Not listed by Google Vision in this project's OCR map:** Gondi, Mundari, Garo, Kokborok, Santali and Bodo. Google Vision is not claimed for these languages.

Selecting a related script or a language hint does not make an unsupported language model-supported. Gondi, Mundari, Khasi, Garo and Kokborok remain an important roadmap area for OCR and translation. Speech recognition has a separate SraVaani route for several of these languages; this does not imply OCR or translation support.

### Google Cloud configuration

1. Enable Cloud Vision API in the Google Cloud project that owns the key.
2. Attach an active billing account and set budget alerts/quotas.
3. Create an API key restricted to Cloud Vision API.
4. Add the key to the backend host as `GOOGLE_CLOUD_VISION_API_KEY`.
5. Keep the key on the backend only. Never place it in frontend code or a `NEXT_PUBLIC_` variable.

To enable Bodhan IndicOCR, create a key at [Bodhan AI Developer Console](https://console.bodhan.ai/) and add `BODHAN_API_KEY` to the backend environment. New accounts currently receive ₹10 starter credit without a card; usage is metered after that credit. The scanner requests explicit cloud-processing consent before sending a file to either provider.

## Translation

The backend integrates **Sarvam Translate** in formal mode. The application's translation map covers 22 Indian languages plus English, including Bengali, Hindi, Assamese, Odia, Tamil, Telugu, Gujarati, Kannada, Malayalam, Marathi, Punjabi, Bodo, Santali, Dogri, Konkani, Kashmiri, Maithili, Manipuri, Nepali, Sanskrit, Sindhi and Urdu.

The Reader lets users select source and target language separately. Long passages are split into bounded provider requests. The source and target must differ.

Gondi, Mundari, Khasi, Garo and Kokborok are not included in the current translation integration. Their automatic translation is not advertised as supported.

Machine translation may miss dialect, idioms, names and context. Compare names, places, dates and figures with the source text.

## AI newspaper companion

The Voice Edition includes document-grounded, multi-turn Q&A powered by **Sarvam-105B Conversations** (\`sarvam-105b-conversations\`).

- Users select one of their own completed newspaper uploads and ask typed questions or send a question captured by the voice input flow.
- OCR text is split into page-aware paragraph chunks. A BM25 lexical retrieval pass selects the most relevant passages before the LLM is called.
- When the selected answer language differs from the newspaper's source language, BharatVoice also translates the question into that source language before retrieval. This supports cross-language lookup (for example, asking in English about a Bengali article) when that Sarvam translation pair is available.
- Users can enable direct voice-question mode: the next Saaras transcript is sent to the selected newspaper automatically. Answer language is selected separately from spoken input language.
- Answers are instructed to use only those retrieved excerpts, preserve attribution, distinguish reported claims from facts, and cite passages as \`[S1]\`, \`[S2]\`, etc.
- The backend validates citation IDs against the passages it actually retrieved. The UI displays the cited excerpt and page number when the OCR text contains page markers.
- If retrieval finds no matching passage, or the LLM does not cite a valid passage, BharatVoice abstains rather than allowing a general model to fill the gap.
- Short conversation history is passed for follow-up questions, but the newest newspaper evidence remains the source of truth.
- Answers can be read aloud with the configured Bulbul v3 server voice.

The first retrieval implementation is **BM25 keyword retrieval**, not a vector embedding or semantic-search system. It works best when the question shares useful terms with the newspaper text. It does not search the live web, other documents, or external news sources, and it cannot guarantee that OCR itself was correct. Citations identify retrieved OCR excerpts, not independently verified facts. Q&A responses are enabled for English, Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia and Punjabi. Language-specific speech availability is a separate capability.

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

### Speech providers and Northeast-language coverage

- **Speech recognition:** Saaras v4 supports 22 scheduled Indian languages plus English, including Assamese, Manipuri, Bodo and Santali. SraVaani 1.0, from ARTPARK-IISc / Project Vaani, is a 65-language/dialect model that lists low-resource languages including Gondi, Garo and Kokborok. BharatVoice currently exposes Gondi, Garo and Kokborok in its voice selector and calls the official public Hugging Face Space through the Gradio API. This uses shared third-party hosting and requires no Google Cloud credential or paid Render machine. The SraVaani checkpoint is MIT-licensed and about 900 MB, but the model repository requires users to accept its access conditions. Automatic mode falls back to SraVaani after Saaras fails or returns no language label.
- **Text translation:** Sarvam Translate supports bidirectional translation across English and the 22 scheduled Indian languages, including Assamese, Manipuri, Bodo and Santali.
- **Text-to-speech:** Sarvam Bulbul v3 remains the first choice for its 11 supported languages. When Bulbul cannot speak the selected language, BharatVoice can use Bodhan Indic-Speak if `BODHAN_API_KEY` is configured. Bodhan lists 13 production languages and 10 preview languages; Manipuri, Bodo and Santali are preview-tier and need speaker review. Gondi, Garo and Kokborok are not listed by Indic-Speak. Otherwise the app attempts an installed browser/device voice when available.
- **Gondi, Garo and Kokborok** have experimental ASR through SraVaani; this is recognition only, not translation or TTS. **Mundari and Khasi** are not listed in the SraVaani 1.0 model card and have no validated speech route in this build. SraVaani publishes language-specific WER measurements that vary widely (for example, Garo 9.5, Manipuri 41.6, Santali 57.3 and Kokborok 68.2 on its reported test sets). A listed language is not a guarantee of usable accuracy; check transcripts with fluent speakers. ARTPARK's DhVaani 0.5 is an interesting 27-language TTS research candidate including Manipuri, Bodo and Santali, but its Hugging Face model card currently identifies a CC-BY-NC-4.0 restriction and the authors have confirmed the inherited non-commercial restriction; do not use it in a monetised service unless ARTPARK provides a separate commercial licence.
- Speech recognition, translation and speech synthesis are separate capabilities. A language appearing in one capability does not imply support in the others.
- Long text-to-speech passages are split into provider-sized chunks and merged into one WAV response. Audio controls are provided if browser autoplay is blocked.

Sarvam services require `SARVAM_API_KEY`, provider access and sufficient credits.

## Technology

| Area | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Framer Motion |
| Backend | Python 3.12, FastAPI, Pydantic 2 |
| Database | PostgreSQL, SQLAlchemy async, Alembic |
| Background infrastructure | Redis and ARQ; the current upload endpoint still runs OCR inline |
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
- Optional Bodhan API key for IndicOCR and Indic-Speak (₹10 starter credit, then metered)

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
    BODHAN_API_KEY=your_bodhan_api_key
    BODHAN_API_BASE_URL=https://api.bodhan.ai/v1
    BODHAN_TTS_VOICE=Kavya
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

Never commit real keys. Use your backend host's secret/environment-variable store in deployment. SraVaani uses the public ARTPARK-IISc Hugging Face Space by default and does not require Google OAuth credentials. `HUGGINGFACE_TOKEN` is optional. Bodhan OCR and TTS are optional hosted APIs: the API key enables them, and usage beyond the limited ₹10 starter credit is metered. Google Gemini requires separate Vertex AI credentials; the default voice workflow does not depend on it.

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

The GitHub Actions backend workflow runs the regression suite. Tests cover Google Vision response parsing, scene and document OCR requests, searchable/scanned PDFs, page ordering, language coverage, chunked WAV generation, BM25 newspaper retrieval, document-scoped Q&A citations, multi-pass news summarization, story/ad separation, source-quote verification, and advertiser/contact-detail verification.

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
- Add `GOOGLE_CLOUD_VISION_API_KEY` and `SARVAM_API_KEY` to the backend environment. Google Vision enables OCR; Sarvam enables translation and Saaras/Bulbul. SraVaani uses the public hosted Space and requires no Google Cloud authentication. Bodhan OCR/TTS are optional: set `BODHAN_API_KEY` to enable them; starter credit is limited and subsequent requests are metered. Optionally set `SRAVAANI_SPACE_ID` and `HUGGINGFACE_TOKEN` for the hosted SraVaani route.
- The backend startup command runs Alembic migrations; ensure the new `0006_google_vision_ocr_mode` migration is applied.
- Check `GET /health`, `GET /ready` and `GET /api/v1/languages` after deployment.

**OCR coverage and quality:** Google Vision uses `DOCUMENT_TEXT_DETECTION` for newspaper pages and `TEXT_DETECTION` for scene photos; it reuses searchable PDF text layers, renders scanned PDF pages at high resolution, and retries once with a contrast/sharpened scan only when no text is found. Bodhan IndicOCR is the stronger Indic document/layout alternative already integrated for its listed 22 Indian languages plus English, including Bodo, Manipuri and Santali; it is metered after its starter credit. For a page on which Bodhan returns no text, BharatVoice now makes one additional request using a grayscale/autocontrast/sharpened variant; this can consume one extra OCR call for that page. Quota, billing, authentication and network failures are not retried. Neither provider lists Gondi, Mundari, Garo or Kokborok as a dedicated OCR language model. Khasi is currently mapped to Google's Latin script OCR and should be treated as experimental, not Khasi-finetuned. PaddleOCR PP-OCRv5 is a useful open-source script baseline (its Devanagari model lists languages including Maithili and Santali in Devanagari), but it does not provide a dedicated Meitei Mayek, Ol Chiki or Gondi/Garo/Kokborok OCR model. Do not equate script compatibility with language-level accuracy. Benchmark every provider against human-transcribed scans and report character error rate (CER), word error rate (WER), layout/reading-order quality, and errors in dates, names and numbers.
 
**Operational limitation:** the current `/documents` endpoint creates a job record but executes OCR inline in the API request. For production or higher traffic, move Google Vision/Bodhan calls to the existing Redis/ARQ worker path, add provider timeout/retry monitoring, and track page-level OCR metadata and cost.

## Roadmap

- Preserve word/line bounding boxes and per-word confidence from Google's `fullTextAnnotation` or Bodhan layout output in the Reader for manual correction.
- Add automatic page rotation, perspective correction, de-skew and region-crop controls before OCR.
- Build a human-grounded OCR benchmark for each focus language and its actual script (including Ol Chiki and Meitei Mayek where source material is available) before advertising tribal OCR support.
- Evaluate PaddleOCR PP-OCRv5 as an optional script-based local baseline only on a worker with enough memory; its Devanagari model is not a substitute for language-finetuned tribal OCR.
- Build a human-transcribed evaluation set for Bengali newspapers, posters and supported scripts; report CER/WER by material and language.
- Add dedicated OCR and translation research for Gondi, Mundari, Khasi, Garo, Kokborok and Santali with community-reviewed data.
- Move all OCR jobs to the worker queue and track model, page count, latency, retry count and cost.
- Evaluate speaker pronunciation by language and add a voice selector using each language's documented Bulbul v3 speakers.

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
