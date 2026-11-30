# Bharat Voice

**News, in your language.** Bharat Voice is a multilingual news-accessibility prototype that helps people turn printed local news and text in the world around them into editable text, translations and speech.

It is designed around a practical sequence:

1. Capture a newspaper, poster, signboard or other text-bearing image.
2. Extract the original text using an OCR route suited to the material.
3. Review and correct the extracted text.
4. Translate between supported Indian languages.
5. Read the source or translation aloud where a suitable speech voice is available.

> **Accuracy note:** No OCR or machine-translation system can guarantee zero errors on every image, font, dialect or language pair. Bharat Voice keeps OCR text editable and asks users to review names, dates, numbers and important claims before relying on or sharing the result.

## Features

### 1. OCR for documents and scene text

The scanner offers three task-oriented routes. The available choices depend on the selected language and the credentials configured on the backend.

| OCR mode | Best suited to | Provider | Cost/configuration |
|---|---|---|---|
| Local document OCR | Searchable PDFs, clear scans and supported scripts | PyMuPDF + Tesseract | Runs locally; requires installed Tesseract trained-data packs |
| Enhanced document OCR | Dense newspapers, multi-column pages, printed forms and tables | Sarvam Vision Document AI Parse | Requires **SARVAM_API_KEY**; paid per-page API usage |
| Scene text | Posters, shop signs, signboards, labels and text in photographs | Google Cloud Vision **TEXT_DETECTION** | Requires **GOOGLE_CLOUD_VISION_API_KEY**; Google Cloud billing/quota applies |

**Local OCR**
- Searchable PDF pages use the embedded text layer before attempting image OCR.
- Scanned PDF pages and images are rendered/preprocessed and passed to Tesseract.
- Image processing includes EXIF orientation correction, grayscale conversion, contrast/sharpness enhancement and bounded upscaling.
- The local OCR route currently includes English, Hindi, Bengali, Assamese, Odia, Tamil and Telugu trained-data mappings.
- Gondi, Mundari, Khasi, Garo and Kokborok are script-level baselines only (Hindi/Devanagari, English/Latin or English+Bengali packs). They are not language-finetuned OCR models.

**Enhanced document OCR**
- Uses Sarvam Vision's asynchronous Document AI Parse API.
- Reads structured document blocks in page and reading order and preserves headings, paragraphs and table markup returned by the provider.
- Sarvam documents support for 22 Indian languages plus English.
- Sarvam Parse accepts up to 20 pages per request. Bharat Voice's application upload limit is 15 MB.
- The scanner asks for consent before sending a file to the paid provider.

**Scene-text OCR**
- Uses Google Cloud Vision **TEXT_DETECTION**, which Google describes as optimized for sparse text in photographs such as road signs.
- The current adapter accepts PNG, JPEG and WEBP images. PDFs should use a document OCR mode.
- Current language hints are provided only for explicitly selected languages. Assamese, Odia, Sanskrit and Urdu are marked experimental by Google's OCR language documentation; results should be checked carefully.
- The scene route is optional and remains unavailable until a Google Cloud Vision key is configured on the backend.

### 2. Reviewable translation reader

The Reader presents the editable original OCR text alongside the translated output. Source and target languages can be selected independently, so supported language pairs can be used in either direction.

The backend integrates Sarvam Translate (**sarvam-translate:v1**) in formal mode. The code's translation map covers **22 Indian languages plus English**:

Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu and Urdu, plus English.

Odia's **or** and **od** application codes map to Sarvam's **od-IN** code. Source and target must be different. Long text is split into bounded chunks before requests are sent.

**Research-language boundary:** Gondi, Mundari, Khasi, Garo and Kokborok are not part of the current Sarvam Translate integration. Their OCR baselines may be explored and manually corrected, but the app must not present their automatic translation as supported.

Machine translation can still miss idioms, dialect, names and context. Verify proper nouns, numbers, dates and place names against the original.

### 3. Voice assistant and speech

- Voice Assistant can record a short audio clip and send it to the configured speech provider.
- Speech modes include transcription in the selected language and supported speech-to-English translation.
- The browser microphone fallback uses browser speech recognition to create a transcript. In translate mode, the recognized transcript is sent to the text-translation API for English output.
- Natural reading and character-by-character spelling modes are available in the client reader/voice UI. Browser spelling pronunciation depends on device-installed voices.
- Speech recognition and text-to-speech availability are not identical across languages. The language capability registry labels each feature separately.
- Gondi, Mundari, Khasi, Garo and Kokborok speech recognition and TTS remain research-required in the current integration.

## Current language support at a glance

| Capability | Current implementation |
|---|---|
| Translation | Sarvam Translate map: 22 Indian languages + English; source/target pairs are routed when both codes are mapped |
| Document OCR | Tesseract local packs, plus Sarvam Vision Parse for its documented 23-language set when configured |
| Scene OCR | Google Cloud Vision for the adapter's explicit list; four language codes are marked experimental |
| Speech recognition | Sarvam Saaras route for codes in the backend speech map; provider key required |
| Text-to-speech | Sarvam Bulbul for the backend TTS map, with browser voices available as a device-dependent fallback |

For the exact live capability registry, call **GET /api/v1/languages** after configuring the backend. A language appearing in the library does not imply every feature is supported for it.

## Technology

| Area | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Framer Motion |
| Backend | Python 3.12, FastAPI, Pydantic 2 |
| Database | PostgreSQL via SQLAlchemy async + Alembic |
| Background infrastructure | Redis and ARQ are present in the project; the current document upload endpoint still runs OCR inline |
| Local OCR | Tesseract, PyMuPDF, Pillow |
| Cloud document OCR | Sarvam Vision Document AI Parse |
| Scene text OCR | Google Cloud Vision REST API |
| Translation and speech | Sarvam Translate, Saaras and Bulbul routes |
| Hosting | Frontend on Vercel; backend can run on Render or another Python host |

## Run locally

### Prerequisites

- Python 3.12
- Node.js 20.9+ (Node.js 22 LTS recommended)
- PostgreSQL
- Tesseract OCR plus the trained-data packs for the scripts you plan to test
- Optional provider credentials for enhanced document OCR, scene OCR, translation and speech

### Backend

From the repository root:

    cd backend
    python -m venv .venv
    # Activate the environment:
    # Windows PowerShell: .venv\Scripts\Activate.ps1
    # macOS/Linux: source .venv/bin/activate
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

Install Tesseract and the language packs needed by your deployment. On Debian/Ubuntu, for example:

    sudo apt-get update
    sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin \
      tesseract-ocr-ben tesseract-ocr-asm tesseract-ocr-ori \
      tesseract-ocr-tam tesseract-ocr-tel

Create a backend **.env** file:

    APP_ENV=development
    SECRET_KEY=replace-with-a-random-secret-of-at-least-32-characters
    DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB_NAME
    REDIS_URL=redis://localhost:6379/0
    CORS_ORIGINS=http://localhost:3000
    ALLOWED_HOSTS=localhost,127.0.0.1
    SARVAM_API_KEY=
    SARVAM_API_BASE_URL=https://api.sarvam.ai
    GOOGLE_CLOUD_VISION_API_KEY=
    TESSERACT_CMD=/usr/bin/tesseract
    STORAGE_BACKEND=local
    LOCAL_STORAGE_PATH=./var/uploads
    FRONTEND_URL=http://localhost:3000

Provider settings:
- Add **SARVAM_API_KEY** to enable Sarvam document OCR, translation and the configured speech services.
- Add **GOOGLE_CLOUD_VISION_API_KEY** to enable scene-text OCR. In Google Cloud, enable the Cloud Vision API, configure billing/quota, and restrict the key to the Cloud Vision API. Keep this key on the backend only; never put it in a **NEXT_PUBLIC_** variable.
- Leave either key empty when that provider is not being used. Its OCR mode will be reported as unconfigured.

Apply migrations and start the API:

    alembic upgrade head
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

### Frontend

In a second terminal:

    cd frontend
    npm install
    npm run dev

Open **http://localhost:3000**. The frontend uses same-origin **/api/v1** requests; **frontend/next.config.ts** forwards those requests to the backend. Configure the rewrite target for your local backend when developing locally.

Useful frontend checks:

    npm run typecheck
    npm run lint
    npm run build

## Tests

From **backend/**:

    python -m pytest -q tests

The backend CI workflow runs the OCR regression suite on pushes and pull requests. Tests cover searchable-PDF text extraction, scanned-PDF fallback, language-pack selection, Sarvam Parse reading order and response parsing, Google Vision scene-text extraction parsing and translation-language capability mapping.

A passing unit-test suite verifies code paths and response handling; it does not certify OCR accuracy on every newspaper, poster, signboard, camera, font or language pair. Real-world accuracy still needs a representative test set with human-checked reference text.

## Upload and review guidance

For best results:
1. Use the original PDF or full-resolution photograph rather than a screenshot or compressed preview.
2. Keep the page flat and upright, avoid glare/shadows, and frame the text tightly.
3. Use **Enhanced document OCR** for dense newspapers and columns; use **Scene text** for sparse text in a poster or signboard photograph.
4. Select the actual source language; a wrong language hint can reduce recognition quality.
5. Review and edit the OCR output before translating.
6. Verify people, place names, dates, phone numbers, prices and figures against the source image.

The Reader's original text field is editable specifically for this review step.

## Deployment notes

- Deploy the frontend from **frontend/** to Vercel.
- Deploy the backend from **backend/** to a Python host such as Render. The backend Dockerfile installs the current Tesseract packs and runs Alembic migrations before starting Uvicorn.
- Configure database, storage, allowed hosts, CORS and provider keys in the backend host's environment.
- After deployment, open **GET /api/v1/health** (if enabled in the current build) and **GET /api/v1/languages** to confirm API and capability state. Do not infer that a provider is enabled just because a frontend option exists.

**Operational limitation:** the current **/documents** upload endpoint creates a job record but runs OCR inline in the API request. This is convenient for a prototype with one hosted API service; before production or larger documents/traffic, move OCR execution to the existing Redis/ARQ worker path, add retry/timeout monitoring and store provider/quality metadata with each document.

## Roadmap

- Build a curated, human-transcribed benchmark for Bengali newspapers, posters, signboards and each focus language.
- Add image-region crop/rotate controls and side-by-side OCR correction with source bounding boxes.
- Add OCR confidence and low-confidence review indicators where supported by the provider response.
- Train or integrate language-specific OCR/translation models with community-reviewed datasets for Gondi, Mundari, Khasi, Garo and Kokborok.
- Move OCR jobs to the worker queue and capture provider, model, latency, cost and error metadata.
- Add pair-wise translation evaluation for named entities, dates, numbers, dialect and formatting.

## Provider references

- [Sarvam Document AI Parse guide](https://docs.sarvam.ai/api/api-guides-tutorials/document-intelligence/how-to/parse)
- [Sarvam Parse API reference](https://docs.sarvam.ai/api-reference/doc-ai/job/parse)
- [Sarvam Vision language and model overview](https://docs.sarvam.ai/api/api-guides-tutorials/models/sarvam-vision)
- [Google Cloud Vision OCR guide](https://docs.cloud.google.com/vision/docs/ocr)
- [Google Cloud Vision OCR language support](https://docs.cloud.google.com/vision/docs/languages)

---

Bharat Voice is a prototype built to make regional news more accessible while being explicit about language coverage, model limitations and the need for human review.
