import asyncio
import json
import re
from typing import Literal
from uuid import UUID

import structlog

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.redis import get_redis_pool
from app.models.entities import Document, Translation, User, VideoDubbingProject
from app.schemas.documents import (
    TranslateRequest,
    TranslateResponse,
    TranslationHistoryItem,
)
from app.services.bodhan import BodhanClient, BodhanNotConfigured, BodhanProviderError
from app.services.google_gemini_speech import (
    GoogleGeminiNotConfigured,
    GoogleGeminiProviderError,
    GoogleGeminiSpeechClient,
)
from app.services.learning_retrieval import (
    EvidenceDocument,
    document_page_count,
    retrieve_evidence_across_documents,
    chunk_document_text,
)
from app.services.sarvam import (
    LANGUAGE_CODES,
    SPEECH_LANGUAGES,
    TRANSLATION_LANGUAGES,
    SarvamClient,
    SarvamNotConfigured,
    SarvamProviderError,
    SarvamUnsupportedLanguage,
)
from app.services.sravaani import (
    SUPPORTED_LANGUAGE_CODES as SRAVAANI_LANGUAGE_CODES,
)
from app.services.sravaani import (
    SraVaaniClient,
    SraVaaniProviderError,
)
from app.services.derivation_evidence import build_concept_evidence, prioritize_concept_chunks
from app.services.free_learning_summarizer import (
    MAX_SUMMARY_INPUT_CHARS,
    SUMMARY_STYLES,
    generate_concept_map,
    summarize_educational_content,
    summarize_newspaper_content,
    extract_verified_newspaper_text,
)
from app.services.local_ocr import get_local_visual_observations as get_document_visual_observations
from app.services.local_language_detection import detect_document_language
from app.services.multimodal_evidence import visual_observations_to_evidence
from app.services.math_speech import verbalize_latex
from app.services.storage import StorageError, get_storage
from app.services.local_learning_assistant import (
    LocalLearningModelError,
    generate_grounded_answer,
    verify_grounded_answer,
)
from app.services.free_web_search import WebSearchError, search_web, should_search_web
from app.services.local_translation import (
    LANGUAGE_TAGS as LOCAL_TRANSLATION_LANGUAGES,
    LocalTranslationError,
    translate_text as local_translate_text,
)
from app.services.sarvam_dubbing import normalize_dubbing_language

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/ai", tags=["newspaper assistant"])
VIDEO_DUBBING_MAX_BYTES = 100 * 1024 * 1024
VIDEO_DUBBING_MIME_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
    ".flv": "video/x-flv",
    ".wmv": "video/x-ms-wmv",
}


def _video_dubbing_payload(project: VideoDubbingProject) -> dict:
    project_id = str(project.id)
    return {
        "id": project_id,
        "original_filename": project.original_filename,
        "source_language": project.source_language,
        "target_language": project.target_language,
        "status": project.status,
        "progress": project.progress,
        "current_step": project.current_step,
        "error_message": project.error_message,
        "created_at": project.created_at.isoformat(),
        "download_url": f"/api/v1/ai/video-dubbing/{project_id}/download"
        if project.dubbed_storage_key else None,
        "preview_url": f"/api/v1/ai/video-dubbing/{project_id}/preview"
        if project.dubbed_storage_key else None,
        "subtitle_url": f"/api/v1/ai/video-dubbing/{project_id}/subtitles"
        if project.subtitle_storage_key else None,
    }



CHAT_RESPONSE_LANGUAGES = set(LOCAL_TRANSLATION_LANGUAGES)
CHAT_LANGUAGE_NAMES = {
    "en": "English", "hi": "Hindi", "bn": "Bengali", "mr": "Marathi",
    "te": "Telugu", "ta": "Tamil", "gu": "Gujarati", "kn": "Kannada",
    "ml": "Malayalam", "or": "Odia", "pa": "Punjabi", "as": "Assamese",
    "brx": "Bodo", "doi": "Dogri", "ks": "Kashmiri", "kok": "Konkani",
    "mai": "Maithili", "mni": "Manipuri", "ne": "Nepali", "sa": "Sanskrit",
    "sat": "Santali", "sd": "Sindhi", "ur": "Urdu",
}

class LearningChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1600)


class LearningChatPageRange(BaseModel):
    document_id: UUID
    first_page: int = Field(ge=1)
    last_page: int = Field(ge=1)


class LearningChatRequest(BaseModel):
    # `document_id` remains for clients that predate multi-document chat.
    document_id: UUID | None = None
    document_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=5)
    page_ranges: list[LearningChatPageRange] = Field(default_factory=list, max_length=5)
    question: str = Field(min_length=2, max_length=1200)
    response_language: str = Field(default="en", min_length=2, max_length=12)
    detected_language: str | None = Field(default=None, max_length=20)
    history: list[LearningChatTurn] = Field(default_factory=list, max_length=8)


class LearningChatSource(BaseModel):
    reference_id: int
    evidence_type: Literal["text", "visual", "web"] = "text"
    document_id: str | None = None
    document_name: str | None = None
    page_number: int | None
    excerpt: str
    chunk_id: str | None = None
    score: float
    retrieval_method: str
    bm25_score: float
    dense_score: float | None = None
    reranker_score: float | None = None
    title: str | None = None
    url: str | None = None


class LearningChatResponse(BaseModel):
    answer: str
    sources: list[LearningChatSource]
    model: str
    grounded: bool
    claims_verified: bool = False
    response_language: str


class TextDetectionRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)


class EducationSummaryRequest(BaseModel):
    document_id: UUID
    summary_style: Literal["quick", "detailed", "exam"] = "quick"
    response_language: str = Field(default="en", min_length=2, max_length=12)
    source_language: str | None = Field(default=None, min_length=2, max_length=12)



class MathToSpeechRequest(BaseModel):
    latex: str = Field(min_length=1, max_length=5000)
    language: str = Field(default="en", min_length=2, max_length=12)


LEARNING_ABSTENTIONS = {
    "en": "I couldn't verify an answer from the selected learning material. Try rephrasing the question or choosing a different section.",
    "hi": "चुनी गई अध्ययन सामग्री से आपके प्रश्न का सत्यापित उत्तर नहीं मिला। प्रश्न को दूसरे तरीके से पूछें या कोई अन्य भाग चुनें।",
    "bn": "নির্বাচিত শিক্ষাসামগ্রী থেকে আপনার প্রশ্নের নির্ভরযোগ্য উত্তর যাচাই করতে পারিনি। প্রশ্নটি অন্যভাবে করুন অথবা অন্য অংশ নির্বাচন করুন।",
    "mr": "निवडलेल्या अभ्यास साहित्यातून तुमच्या प्रश्नाचे पडताळलेले उत्तर मिळाले नाही. प्रश्न वेगळ्या पद्धतीने विचारा किंवा दुसरा विभाग निवडा.",
    "te": "ఎంచుకున్న అభ్యాస सामग्री నుంచి మీ ప్రశ్నకు ధృవీకరించిన సమాధానం కనుగొనలేకపోయాను. ప్రశ్నను మరో విధంగా అడగండి లేదా వేరే భాగాన్ని ఎంచుకోండి.",
    "ta": "தேர்ந்தெடுத்த கற்றல் உள்ளடக்கத்தில் உங்கள் கேள்விக்கான உறுதிப்படுத்தப்பட்ட பதிலைக் கண்டறிய முடியவில்லை. கேள்வியை வேறு விதமாகக் கேளுங்கள் அல்லது வேறு பகுதியைத் தேர்ந்தெடுக்கவும்.",
    "gu": "પસંદ કરેલી અભ્યાસ સામગ્રીમાંથી તમારા પ્રશ્નનો ચકાસેલો જવાબ મળી શક્યો નથી. પ્રશ્નને બીજી રીતે પૂછો અથવા બીજો વિભાગ પસંદ કરો.",
    "kn": "ಆಯ್ಕೆಮಾಡಿದ ಕಲಿಕಾ ವಿಷಯದಿಂದ ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಪರಿಶೀಲಿಸಿದ ಉತ್ತರವನ್ನು ಕಂಡುಹಿಡಿಯಲಾಗಲಿಲ್ಲ. ಪ್ರಶ್ನೆಯನ್ನು ಬೇರೆ ರೀತಿಯಲ್ಲಿ ಕೇಳಿ ಅಥವಾ ಬೇರೆ ವಿಭಾಗವನ್ನು ಆಯ್ಕೆಮಾಡಿ.",
    "ml": "തിരഞ്ഞെടുത്ത പഠനസാമഗ്രിയിൽ നിന്ന് നിങ്ങളുടെ ചോദ്യത്തിന് സ്ഥിരീകരിച്ച ഉത്തരം കണ്ടെത്താനായില്ല. ചോദ്യം മറ്റൊരു രീതിയിൽ ചോദിക്കുകയോ മറ്റൊരു ഭാഗം തിരഞ്ഞെടുക്കുകയോ ചെയ്യുക.",
    "or": "ବଛାଯାଇଥିବା ଶିକ୍ଷା ସାମଗ୍ରୀରୁ ଆପଣଙ୍କ ପ୍ରଶ୍ନର ଯାଞ୍ଚ ହୋଇଥିବା ଉତ୍ତର ମିଳିଲା ନାହିଁ। ପ୍ରଶ୍ନଟିକୁ ଅନ୍ୟ ଭାବରେ ପଚାରନ୍ତୁ କିମ୍ବା ଅନ୍ୟ ଅଂଶ ବାଛନ୍ତୁ।",
    "pa": "ਚੁਣੀ ਗਈ ਸਿੱਖਣ ਸਮੱਗਰੀ ਤੋਂ ਤੁਹਾਡੇ ਸਵਾਲ ਦਾ ਜਾਂਚਿਆ ਹੋਇਆ ਜਵਾਬ ਨਹੀਂ ਮਿਲਿਆ। ਸਵਾਲ ਨੂੰ ਹੋਰ ਤਰੀਕੇ ਨਾਲ ਪੁੱਛੋ ਜਾਂ ਹੋਰ ਭਾਗ ਚੁਣੋ।",
}


def _learning_abstention(language: str) -> str:
    return LEARNING_ABSTENTIONS.get(language, LEARNING_ABSTENTIONS["en"])


def _normalize_audio_content_type(content_type: str | None) -> str:
    """Strip MediaRecorder codec parameters before passing uploads to speech providers."""
    normalized = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    return normalized or "application/octet-stream"


def _provider_http_error(exc: Exception) -> HTTPException:
    logger.warning("upstream_provider_request_failed", error_type=type(exc).__name__)
    if isinstance(exc, SarvamNotConfigured):
        return HTTPException(
            503,
            "Study summaries need SARVAM_API_KEY configured on the Render backend.",
        )
    if isinstance(exc, GoogleGeminiNotConfigured):
        return HTTPException(503, "The selected speech service is not configured on this deployment.")
    if isinstance(exc, SarvamProviderError):
        # SarvamClient limits provider details to a short, credential-free message.
        detail = str(exc).strip()
        return HTTPException(
            502,
            detail[:400] if detail else "Sarvam could not complete the request. Check the provider status and account quota.",
        )
    return HTTPException(502, "The selected service is temporarily unavailable. Please try again later.")


async def _transcribe_audio(
    filename: str,
    content_type: str,
    audio: bytes,
    language_code: str,
    provider: str,
    mode: str = "transcribe",
) -> dict:
    """Use a selected ASR engine or fall back to SraVaani after Sarvam."""
    selected = (provider if isinstance(provider, str) and provider.strip() else "auto").strip().lower()
    if selected not in {"auto", "sarvam", "google", "sravaani"}:
        raise HTTPException(
            422,
            "speech_provider must be 'auto', 'sarvam', 'google' or 'sravaani'.",
        )

    requested = (language_code or "unknown").strip().lower().replace("_", "-")
    requested_short = requested.split("-", 1)[0]
    if selected == "auto" and requested_short in SRAVAANI_LANGUAGE_CODES and requested_short not in SPEECH_LANGUAGES:
        selected = "sravaani"

    if selected == "sravaani":
        try:
            return await SraVaaniClient().speech_to_text(
                filename, content_type, audio, language_code
            )
        except SraVaaniProviderError as exc:
            raise _provider_http_error(exc) from exc

    if selected == "google":
        if mode != "transcribe":
            raise HTTPException(
                422,
                "Google Gemini selection currently supports original-language transcription only.",
            )
        try:
            return await GoogleGeminiSpeechClient().speech_to_text(
                filename, content_type, audio, language_code
            )
        except (GoogleGeminiNotConfigured, GoogleGeminiProviderError) as exc:
            raise _provider_http_error(exc) from exc

    sarvam_error: Exception | None = None
    sarvam_recognition: dict | None = None
    try:
        recognition = await SarvamClient().speech_to_text(
            filename, content_type, audio, language_code, mode
        )
        detected = str(recognition.get("language_code") or "").strip().lower()
        has_detected_language = bool(detected and detected not in {"unknown", "null"})
        has_manual_language = requested_short not in {"", "unknown", "auto"}
        if selected == "sarvam" or has_detected_language or has_manual_language:
            return recognition
        sarvam_recognition = recognition
        sarvam_error = SarvamProviderError(
            "Saaras returned a transcript without a reliable language label."
        )
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        sarvam_error = exc

    if selected == "sarvam":
        raise _provider_http_error(sarvam_error or SarvamProviderError("Sarvam ASR failed"))

    # Gemini is optional and only attempted when Google Cloud credentials are
    # configured. SraVaani is the free Indian ASR fallback and remains available
    # without Google Vertex AI or a paid cloud plan.
    if mode == "transcribe" and settings.google_cloud_project_id:
        try:
            return await GoogleGeminiSpeechClient().speech_to_text(
                filename, content_type, audio, language_code
            )
        except (GoogleGeminiNotConfigured, GoogleGeminiProviderError):
            pass

    try:
        return await SraVaaniClient().speech_to_text(
            filename, content_type, audio, language_code
        )
    except SraVaaniProviderError as sravaani_error:
        if sarvam_recognition and str(sarvam_recognition.get("transcript") or "").strip():
            # Keep a usable transcript even when the fallback demo is sleeping,
            # rate-limited or temporarily unavailable.
            sarvam_recognition["provider"] = "Sarvam Saaras v4 · language label unavailable; SraVaani fallback failed"
            sarvam_recognition["fallback_notice"] = str(sravaani_error)
            return sarvam_recognition
        if sarvam_error:
            raise HTTPException(
                502,
                f"Sarvam speech failed ({sarvam_error}); SraVaani hosted fallback also failed ({sravaani_error}).",
            ) from sravaani_error
        raise _provider_http_error(sravaani_error) from sravaani_error


@router.post("/translate", response_model=TranslateResponse)
async def translate(
    payload: TranslateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    source = payload.source_language.lower().split("-", 1)[0]
    target = payload.target_language.lower().split("-", 1)[0]
    if source not in LOCAL_TRANSLATION_LANGUAGES or target not in LOCAL_TRANSLATION_LANGUAGES:
        raise HTTPException(
            422,
            "Offline translation currently covers English and the 22 scheduled Indic languages. "
            "Gondi, Mundari, Khasi, Garo and Kokborok need separately validated models.",
        )
    if not payload.text.strip():
        raise HTTPException(422, "Add or extract some document text before translating.")
    document = None
    if payload.document_id:
        document = await db.scalar(
            select(Document).where(Document.id == payload.document_id, Document.user_id == user.id)
        )
        if not document:
            raise HTTPException(404, "Document not found")
    if source == target:
        result = payload.text
    else:
        try:
            result = await local_translate_text(payload.text, source, target)
        except LocalTranslationError as exc:
            logger.warning(
                "offline_translation_unavailable",
                source_language=source,
                target_language=target,
                error_type=type(exc).__name__,
            )
            raise HTTPException(503, str(exc)) from exc
    record = Translation(
        user_id=user.id,
        document_id=document.id if document else None,
        source_language=source,
        target_language=target,
        source_text=payload.text,
        translated_text=result,
        provider="IndicTrans2 (local)" if source != target else "No-op (same language)",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return TranslateResponse(
        translated_text=result,
        provider=record.provider,
        source_language=source,
        target_language=target,
        translation_id=str(record.id),
    )


@router.get("/translations", response_model=list[TranslationHistoryItem])
async def translation_history(
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    rows = (
        await db.scalars(
            select(Translation)
            .where(Translation.user_id == user.id)
            .order_by(desc(Translation.created_at))
            .limit(limit)
            .offset(max(0, offset))
        )
    ).all()
    return [
        TranslationHistoryItem(
            id=str(row.id),
            document_id=str(row.document_id) if row.document_id else None,
            source_language=row.source_language,
            target_language=row.target_language,
            source_preview=row.source_text[:180],
            translated_preview=row.translated_text[:180],
            provider=row.provider,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/detect-language")
async def detect_language(payload: TextDetectionRequest, user: User = Depends(get_current_user)):
    if len(payload.text) > 12000:
        raise HTTPException(413, "Text exceeds the 12,000 character limit")
    prediction = await asyncio.to_thread(detect_document_language, payload.text)
    language = prediction.get("language")
    return {
        "detected": bool(language),
        "language": language,
        "confidence": prediction.get("confidence"),
        "script_family": prediction.get("script_family"),
        "script_purity": prediction.get("script_purity"),
        "needs_review": bool(prediction.get("needs_review", True)),
        "provider": "Lingua + local Unicode script identification",
        "paid_api_used": False,
        "note": (
            "The exact language could not be identified confidently. Shared scripts such as "
            "Bengali-Assamese, Devanagari and Arabic-derived writing need user confirmation."
            if not language else
            "Local language identification is a candidate. Confirm the source language before translation."
        ),
    }


@router.post("/education-summary")
async def education_summary(
    payload: EducationSummaryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await db.scalar(
        select(Document).where(
            Document.id == payload.document_id,
            Document.user_id == user.id,
        )
    )
    if not document:
        raise HTTPException(404, "Learning document not found.")
    if document.status.value != "completed" or not (document.ocr_text or "").strip():
        raise HTTPException(409, "Wait for document processing to finish before generating a study summary.")
    normalized_language = payload.response_language.lower().split("-", 1)[0]
    if normalized_language not in LOCAL_TRANSLATION_LANGUAGES:
        raise HTTPException(
            422,
            "Choose English or one of the 22 scheduled Indic languages supported by the offline translation model.",
        )
    if payload.summary_style not in {"quick", "detailed"}:
        raise HTTPException(422, "Choose quick or detailed newspaper digest mode.")
    source_text = document.ocr_text or ""
    try:
        document_structure = json.loads(document.ocr_structured or "{}")
    except (TypeError, json.JSONDecodeError):
        document_structure = {}
    native_tables = (
        document_structure.get("native_tables", [])
        if isinstance(document_structure, dict) else []
    )
    native_tables = native_tables if isinstance(native_tables, list) else []
    newspaper = document_structure.get("newspaper", {}) if isinstance(document_structure, dict) else {}
    newspaper = newspaper if isinstance(newspaper, dict) else {}
    news_blocks = newspaper.get("news_blocks", [])
    news_blocks = news_blocks if isinstance(news_blocks, list) else []
    if newspaper.get("version") != "newspaper-classifier-v2":
        raise HTTPException(
            409,
            "This newspaper was processed before article/ad separation was available. Reprocess the PDF before generating a newspaper digest.",
        )
    articles = newspaper.get("articles", [])
    articles = [item for item in articles if isinstance(item, dict) and str(item.get("text") or "").strip()] if isinstance(articles, list) else []
    if not articles:
        raise HTTPException(
            422,
            "No article text could be separated confidently. Check the original newspaper pages or reprocess a clearer PDF; advertisements will not be mixed into a fallback summary.",
        )
    source_text = extract_verified_newspaper_text(articles)
    if not source_text:
        raise HTTPException(
            422,
            "No independently OCR-verified editorial text is available. Review the newspaper pages before generating a digest.",
        )
    if len(source_text) > MAX_SUMMARY_INPUT_CHARS:
        raise HTTPException(
            413,
            "The classified newspaper article text exceeds the 72,000 character digest limit. Split the edition into smaller PDFs.",
        )
    newspaper_warning = (
        "Article and advertisement separation is heuristic. Review the separated blocks and original page before relying on this digest."
    )
    # Newspaper digests use OCR layout and article candidates; skip the unrelated
    # educational formula/diagram tutor pass to reduce latency and CPU pressure.
    visual_regions: list[dict] = []
    visual_analysis_warning = None

    def normalize_latex(value: str) -> str:
        value = re.sub(r"\\(?:left|right)\b", "", value)
        return re.sub(r"\s+", "", value)

    formula_candidates = []
    for item in visual_regions:
        if item.get("detected_kind") not in {"formula", "mixed_page", "mathematical_formula", "equation", "expression"}:
            continue
        observation = item.get("observation")
        observation = observation if isinstance(observation, dict) else {}
        pix2text_candidate = item.get("pix2text_latex_candidate")
        vision_candidate = (
            item.get("qwen_latex_candidate")
            or observation.get("latex_candidate")
        )
        if not vision_candidate and str(observation.get("kind") or "").lower() == "formula":
            vision_candidate = observation.get("transcription")
        paddle_formula_text = (
            item.get("paddle_formula_text")
            or item.get("ocr_text")
            or ""
        )
        # Keep detected formulas visible even when the second-pass candidate is
        # unavailable. The primary Paddle OCR text remains the source transcription.
        if not pix2text_candidate and not vision_candidate and not paddle_formula_text:
            continue
        agreement = None
        if isinstance(pix2text_candidate, str) and isinstance(vision_candidate, str):
            agreement = normalize_latex(pix2text_candidate) == normalize_latex(vision_candidate)
        formula_candidates.append({
            "page": item.get("page"),
            "region_id": item.get("region_id"),
            "ocr_text": item.get("ocr_text") or "",
            "paddle_ocr_formula_text": paddle_formula_text,
            "pix2text_latex_candidate": pix2text_candidate,
            "vision_latex_candidate": vision_candidate,
            "independent_candidates_agree": agreement,
            "review_status": "unverified",
            "detection_source": item.get("detection_source"),
        })

    visual_notes = visual_regions
    visual_failures = [
        item for item in visual_regions if item.get("status") == "visual_analysis_failed"
    ]
    if visual_failures and not visual_analysis_warning:
        visual_analysis_warning = (
            f"{len(visual_failures)} visual region(s) could not be inspected. "
            "The original OCR text was retained; check those regions against the source page."
        )

    try:
        summary = await asyncio.to_thread(
            summarize_newspaper_content,
            articles,
            style=payload.summary_style,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    explicit_source = (payload.source_language or "").lower().replace("_", "-").split("-", 1)[0]
    stored_source = (document.source_language or "").lower().replace("_", "-").split("-", 1)[0]
    if explicit_source not in {"", "auto", "unknown"}:
        source_language = explicit_source
    elif stored_source not in {"", "auto", "unknown"} and getattr(document, "language_confidence", None) is None:
        # Only trust a stored source language without a confidence score when it
        # was explicitly selected by the reader; auto-detected language is rerun
        # on editorial text so multilingual ads cannot dominate the decision.
        source_language = stored_source
    else:
        language_result = await asyncio.to_thread(detect_document_language, source_text)
        source_language = str(language_result.get("language") or "").lower()
    if source_language in {"", "auto", "unknown"}:
        raise HTTPException(
            422,
            "The article language is ambiguous. Choose the newspaper source language before generating its summary.",
        )
    if source_language not in LOCAL_TRANSLATION_LANGUAGES:
        raise HTTPException(
            422,
            "This article language is not supported by the configured offline translation model.",
        )
    translated_summary = summary
    translation_applied = False
    translation_warning = None
    if normalized_language != source_language:
        try:
            translated_summary = await local_translate_text(
                summary, source_language, normalized_language
            )
            translation_applied = True
        except LocalTranslationError as exc:
            # A small CPU deployment may not carry the large IndicTrans2 weights.
            # Keep the valid source-language summary rather than failing the whole task.
            translation_warning = (
                "Translation is not configured on this lightweight deployment. "
                "The source-language summary is available below."
            )
            logger.warning(
                "offline_summary_translation_unavailable",
                source_language=source_language,
                target_language=normalized_language,
                error_type=type(exc).__name__,
            )

    concept_chunks = await asyncio.to_thread(
        chunk_document_text,
        source_text,
        1000,
    )
    # Keep formula-bearing source pages and their local context in the tutor
    # window, while preserving evenly sampled coverage of the rest of the document.
    concept_chunks = prioritize_concept_chunks(
        concept_chunks,
        formula_candidates,
        source_text,
        max_chunks=8,
    )
    concept_evidence = build_concept_evidence(
        concept_chunks,
        formula_candidates,
        source_text,
        max_formula_candidates=12,
    )
    conceptual_explanation = ""
    conceptual_explanation_source = ""
    conceptual_sources: list[dict] = []
    conceptual_claims_verified = False
    conceptual_review_warning = None
    if False and concept_evidence:
        concept_parts = []
        for item in concept_evidence:
            page = f" [Page {item['page_number']}]" if item["page_number"] else ""
            concept_parts.append(
                f"[S{item['reference_id']}] [{document.original_filename}]{page}\n{item['text']}"
            )
        concept_evidence_block = "\n\n".join(concept_parts)
        concept_ids = {f"S{item['reference_id']}" for item in concept_evidence}
        concept_prompt = (
            f"Explain the central ideas in this material for a student. "
            f"Summary style: {payload.summary_style}. "
            "Define the concepts, explain why they matter, and connect related ideas only "
            "where the source supports the connection. For every source-supported mathematical "
            "derivation, identify the starting expression, define each visible symbol, and explain "
            "the transition from one line to the next in numbered steps. You may show a standard "
            "algebraic manipulation needed to explain a visible transition, but label it as an "
            "explanatory step rather than claiming it was written in the source. Preserve signs, "
            "indices, bounds, units and assumptions exactly. Never silently repair ambiguous OCR. "
            "If a symbol, step or assumption is unreadable or missing, mark it [needs source review] "
            "and explain what cannot be established. Cite every factual or mathematical claim using "
            "the supplied [S#] references. Do not invent examples, equations or unsupported results."
        )
        try:
            generated_explanation = await generate_grounded_answer(
                concept_prompt,
                source_language,
                concept_evidence_block,
                history=[],
                max_tokens=1200,
            )
            (
                conceptual_explanation_source,
                used_concept_ids,
                conceptual_claims_verified,
            ) = await verify_grounded_answer(
                generated_explanation,
                concept_evidence_block,
                concept_ids,
            )
            if not conceptual_explanation_source:
                conceptual_review_warning = (
                    "The local explanation did not pass the evidence review. "
                    "The extractive revision notes are available; check the source pages for conceptual details."
                )
            else:
                for item in concept_evidence:
                    if f"S{item['reference_id']}" in used_concept_ids:
                        conceptual_sources.append({
                            "reference_id": item["reference_id"],
                            "document_id": str(document.id),
                            "document_name": document.original_filename,
                            "page_number": item["page_number"],
                            "excerpt": item["text"][:650],
                        })
                conceptual_explanation = conceptual_explanation_source
                if normalized_language != source_language:
                    conceptual_explanation = await local_translate_text(
                        conceptual_explanation_source,
                        source_language,
                        normalized_language,
                    )
        except LocalLearningModelError as exc:
            conceptual_review_warning = (
                "Conceptual explanations are unavailable in this lightweight deployment "
                "because the local tutor model is not installed. The source-grounded notes remain available."
            )
            logger.warning(
                "local_concept_explanation_unavailable",
                error_type=type(exc).__name__,
            )
        except LocalTranslationError as exc:
            conceptual_review_warning = (
                "The explanation is available in the source language; local translation "
                "is not installed on this lightweight deployment."
            )
            logger.warning(
                "local_concept_translation_unavailable",
                source_language=source_language,
                target_language=normalized_language,
                error_type=type(exc).__name__,
            )

    concept_map = generate_concept_map(summary)
    concept_map_warning = (
        "Automatic concept maps remain disabled until a local evidence-checked relation extractor is configured."
    )

    return {
        "summary": translated_summary,
        "source_summary": summary,
        "conceptual_explanation": conceptual_explanation,
        "source_conceptual_explanation": conceptual_explanation_source,
        "conceptual_sources": conceptual_sources,
        "conceptual_claims_verified": conceptual_claims_verified,
        "conceptual_review_warning": conceptual_review_warning,
        "concept_map": concept_map,
        "concept_map_warning": concept_map_warning,
        "summary_style": payload.summary_style,
        "newspaper_classification": newspaper.get("counts", {}),
        "ocr_verification": document_structure.get("ocr_verification", {}),
        "newspaper_warning": newspaper_warning,
        "newspaper_content": {
            "news_blocks": news_blocks[:80],
            "articles": newspaper.get("articles", [])[:40],
            "advertisements": newspaper.get("advertisements", [])[:30],
            "classifieds": newspaper.get("classifieds", [])[:30],
            "advertisement_candidates": newspaper.get("advertisement_candidates", [])[:30],
            "review_blocks": newspaper.get("review_blocks", [])[:40],
            "counts": newspaper.get("counts", {}),
        },
        "response_language": normalized_language,
        "requested_response_language": normalized_language,
        "translation_applied": translation_applied,
        "translation_warning": translation_warning,
        "translation_provider": "IndicTrans2 (local)" if translation_applied else None,
        "summary_mode": (
            "offline_source_grounded_newspaper_digest"
        ),
        "document_id": str(document.id),
        "document_name": document.original_filename,
        "source_language": source_language,
        "characters_processed": len(source_text),
        "visual_regions_analyzed": len([item for item in visual_regions if item.get("status") == "model_interpretation_unverified"]),
        "visual_regions_needing_review": len([item for item in visual_regions if item.get("needs_human_review")]),
        "visual_regions_failed": len(visual_failures),
        "visual_layout_pages_analyzed": sum(
            1 for page in (document_structure.get("pages", []) if isinstance(document_structure, dict) else [])
            if isinstance(page, dict) and page.get("extraction_method") == "paddleocr_vl_1_8_local"
        ),
        "visual_regions_sent_to_vision": len([
            item for item in visual_regions
            if "Qwen2.5-VL" in str(item.get("detection_source") or "")
        ]),
        "local_ocr_review_regions": len(visual_regions),
        "local_layout_enabled": any(
            isinstance(page, dict) and page.get("extraction_method") == "paddleocr_vl_1_8_local"
            for page in (document_structure.get("pages", []) if isinstance(document_structure, dict) else [])
        ),
        "formula_candidates": formula_candidates,
        "native_tables": native_tables,
        "visual_model_status": document_structure.get("visual_model_status", "not_checked"),
        "math_model_status": document_structure.get("math_model_status", "not_checked"),
        "handwriting_model_status": document_structure.get("handwriting_model_status", "not_checked"),
        "visual_observations": [
            {
                "page": item.get("page"),
                "region_id": item.get("region_id"),
                "detected_kind": item.get("detected_kind"),
                "detection_source": item.get("detection_source"),
                "structural_description": (
                    item.get("observation", {}).get("structural_description")
                    if isinstance(item.get("observation"), dict) else None
                ),
                "labels": (
                    item.get("observation", {}).get("labels")
                    if isinstance(item.get("observation"), dict) else None
                ),
                "relationships": (
                    item.get("observation", {}).get("relationships")
                    if isinstance(item.get("observation"), dict) else None
                ),
                "transcription": (
                    item.get("observation", {}).get("transcription")
                    if isinstance(item.get("observation"), dict) else None
                ),
                "latex_candidate": (
                    item.get("observation", {}).get("latex_candidate")
                    if isinstance(item.get("observation"), dict) else None
                ),
                "ocr_text": item.get("ocr_text") or "",
                "ocr_confidence": item.get("ocr_confidence"),
                "needs_human_review": bool(item.get("needs_human_review", True)),
                "candidate_type": item.get("candidate_type"),
                "uncertainties": (
                    item.get("observation", {}).get("uncertainties")
                    if isinstance(item.get("observation"), dict) else []
                ),
                "review_status": "unverified",
            }
            for item in visual_notes
            if item.get("status") in {"model_interpretation_unverified", "needs_human_review"}
            and item.get("detected_kind") in {
                "figure", "table", "handwriting", "low_confidence_region",
                "low_confidence_text", "embedded_image_or_diagram",
                "vector_graphic_or_diagram", "formula", "mathematical_formula",
                "equation", "expression", "image", "diagram", "chart", "graph",
                "illustration", "flowchart", "plot", "schematic", "infographic",
                "picture", "graphic",
            }
        ],
        "visual_analysis_warning": visual_analysis_warning,
    }


@router.post("/video-dubbing")
async def create_video_dubbing(
    file: UploadFile = File(...),
    source_language: str = Form(default="en"),
    target_language: str = Form(...),
    cost_consent: bool = Form(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Queue an authenticated video-dubbing job; processing runs in the ARQ worker."""
    if not cost_consent:
        raise HTTPException(400, "Confirm that you understand third-party dubbing charges may apply.")
    if not settings.sarvam_ready:
        raise HTTPException(503, "Video dubbing is not available on this deployment right now.")

    filename = (file.filename or "learning-video").strip()
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    extension = f".{suffix}"
    content_type = VIDEO_DUBBING_MIME_TYPES.get(extension)
    if not content_type:
        raise HTTPException(415, "Upload a supported video file: MP4, MOV, MKV, WebM, AVI, FLV or WMV.")

    try:
        source_code = normalize_dubbing_language(source_language, allow_auto=True)
        target_code = normalize_dubbing_language(target_language)
        if source_code == target_code:
            raise ValueError("Choose a target language different from the video source language.")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    data = await file.read(VIDEO_DUBBING_MAX_BYTES + 1)
    if not data:
        raise HTTPException(422, "The selected video is empty.")
    if len(data) > VIDEO_DUBBING_MAX_BYTES:
        raise HTTPException(413, "This prototype accepts video files up to 100 MB.")

    try:
        storage_key = await get_storage().put(data, extension)
    except StorageError as exc:
        raise HTTPException(503, "Private video storage is not available.") from exc

    project = VideoDubbingProject(
        user_id=user.id,
        original_filename=filename[:255],
        source_storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(data),
        source_language=source_code,
        target_language=target_code,
        status="queued",
        progress=0,
        current_step="Waiting for a worker",
    )
    db.add(project)
    try:
        await db.commit()
        await db.refresh(project)
    except Exception:
        await get_storage().delete(storage_key)
        raise

    try:
        redis = get_redis_pool()
        await redis.enqueue_job("run_video_dubbing", str(project.id), str(user.id))
    except Exception as exc:
        project.status = "failed"
        project.error_message = "The background worker queue is unavailable. Please try again later."
        project.current_step = "Queue unavailable"
        await db.commit()
        raise HTTPException(503, project.error_message) from exc

    return _video_dubbing_payload(project)


@router.get("/video-dubbing/{project_id}")
async def get_video_dubbing(
    project_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await db.scalar(
        select(VideoDubbingProject).where(
            VideoDubbingProject.id == project_id,
            VideoDubbingProject.user_id == user.id,
        )
    )
    if not project:
        raise HTTPException(404, "Video dubbing project not found.")
    return _video_dubbing_payload(project)


@router.get("/video-dubbing/{project_id}/download")
async def download_dubbed_video(
    project_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await db.scalar(
        select(VideoDubbingProject).where(
            VideoDubbingProject.id == project_id,
            VideoDubbingProject.user_id == user.id,
        )
    )
    if not project:
        raise HTTPException(404, "Video dubbing project not found.")
    if not project.dubbed_storage_key:
        raise HTTPException(409, "The dubbed video is not ready yet.")
    try:
        content = await get_storage().get(project.dubbed_storage_key)
    except StorageError as exc:
        raise HTTPException(404, "The dubbed video is no longer available.") from exc
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", project.original_filename.rsplit(".", 1)[0])[:120]
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": f'attachment; filename="{safe_name or "bharatvoice-dub"}.mp4"'},
    )


@router.get("/video-dubbing/{project_id}/preview")
async def preview_dubbed_video(
    project_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await db.scalar(
        select(VideoDubbingProject).where(
            VideoDubbingProject.id == project_id,
            VideoDubbingProject.user_id == user.id,
        )
    )
    if not project:
        raise HTTPException(404, "Video dubbing project not found.")
    if not project.dubbed_storage_key:
        raise HTTPException(409, "The dubbed video is not ready yet.")
    try:
        content = await get_storage().get(project.dubbed_storage_key)
    except StorageError as exc:
        raise HTTPException(404, "The dubbed video is no longer available.") from exc
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": "inline"},
    )


@router.get("/video-dubbing/{project_id}/subtitles")
async def download_dubbing_subtitles(
    project_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await db.scalar(
        select(VideoDubbingProject).where(
            VideoDubbingProject.id == project_id,
            VideoDubbingProject.user_id == user.id,
        )
    )
    if not project:
        raise HTTPException(404, "Video dubbing project not found.")
    if not project.subtitle_storage_key:
        raise HTTPException(404, "Subtitles are not available for this video.")
    try:
        content = await get_storage().get(project.subtitle_storage_key)
    except StorageError as exc:
        raise HTTPException(404, "The subtitle file is no longer available.") from exc
    return Response(
        content=content,
        media_type="application/x-subrip",
        headers={"Content-Disposition": 'attachment; filename="bharatvoice-subtitles.srt"'},
    )


@router.post("/learning-chat", response_model=LearningChatResponse)
async def learning_chat(
    payload: LearningChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document_ids = payload.document_ids or ([payload.document_id] if payload.document_id else [])
    if not document_ids:
        message = "Choose at least one newspaper to ask about."
        raise HTTPException(422, message)
    if len(set(document_ids)) != len(document_ids):
        raise HTTPException(422, "Choose each newspaper only once.")
    if payload.document_id and payload.document_ids and payload.document_id not in payload.document_ids:
        raise HTTPException(422, "The primary newspaper must also appear in document_ids.")

    page_ranges: dict[str, tuple[int, int]] = {}
    selected_id_strings = {str(document_id) for document_id in document_ids}
    for page_range in payload.page_ranges:
        document_key = str(page_range.document_id)
        if document_key not in selected_id_strings:
            raise HTTPException(422, "Page ranges can only be set for selected newspapers.")
        if document_key in page_ranges:
            raise HTTPException(422, "Choose one page range per learning document.")
        if page_range.last_page < page_range.first_page:
            raise HTTPException(422, "A page range must end on or after its first page.")
        page_ranges[document_key] = (page_range.first_page, page_range.last_page)

    if len(document_ids) == 1:
        document = await db.scalar(
            select(Document).where(
                Document.id == document_ids[0],
                Document.user_id == user.id,
            )
        )
        documents = [document] if document else []
    else:
        documents = (await db.scalars(
            select(Document).where(
                Document.id.in_(document_ids),
                Document.user_id == user.id,
            )
        )).all()
    if len(documents) != len(document_ids):
        raise HTTPException(404, "That newspaper was not found in your account.")
    documents_by_id = {str(document.id): document for document in documents}
    ordered_documents = [documents_by_id[str(document_id)] for document_id in document_ids]
    if any(
        document.status.value != "completed" or not (document.ocr_text or "").strip()
        for document in ordered_documents
    ):
        message = "Wait for newspaper extraction to finish before asking questions."
        raise HTTPException(409, message)
    for document in ordered_documents:
        document_key = str(document.id)
        page_count = document_page_count(document.ocr_text or "")
        page_range = page_ranges.get(document_key, (1, page_count))
        if page_range[0] < 1 or page_range[1] > page_count:
            raise HTTPException(
                422,
                f"Choose pages from 1 to {page_count} for {document.original_filename}.",
            )
        page_ranges[document_key] = page_range

    requested_response_language = payload.response_language.lower().split("-", 1)[0]
    detected_language = (payload.detected_language or "").lower().split("-", 1)[0]
    # Keep the spoken question language separate from the requested answer language.
    # Saaras detection informs query translation/retrieval only; it must never override
    # the user's selected language for the generated answer and its subsequent TTS.
    response_language = requested_response_language
    question_language = (
        detected_language
        if detected_language in LOCAL_TRANSLATION_LANGUAGES
        else response_language
    )
    if response_language not in CHAT_RESPONSE_LANGUAGES:
        raise HTTPException(
            422,
            "Choose English or one of the 22 scheduled Indic languages supported by the offline translation model.",
        )
    newspaper_text_by_document: dict[str, str] = {}
    for document in ordered_documents:
        try:
            structure = json.loads(document.ocr_structured or "{}")
        except (TypeError, json.JSONDecodeError):
            structure = {}
        newspaper = structure.get("newspaper", {}) if isinstance(structure, dict) else {}
        if not isinstance(newspaper, dict) or newspaper.get("version") != "newspaper-classifier-v2":
            raise HTTPException(
                409,
                f"{document.original_filename} needs reprocessing before newspaper Q&A can exclude advertisements safely.",
            )
        articles = newspaper.get("articles", [])
        articles = [item for item in articles if isinstance(item, dict) and str(item.get("text") or "").strip()] if isinstance(articles, list) else []
        editorial_text = "\n\n".join(
            f"--- Page {item.get('page', 1)} ---\n{item.get('text', '')}"
            for item in articles
        ).strip()
        if not editorial_text:
            raise HTTPException(
                422,
                f"No article text could be separated confidently from {document.original_filename}. Check the source pages before asking questions.",
            )
        newspaper_text_by_document[str(document.id)] = editorial_text

    prior_user_context = [
        turn.content for turn in payload.history[-6:] if turn.role == "user"
    ]
    retrieval_queries = [*prior_user_context, payload.question]
    # Add one translated query for each distinct source language represented in
    # the selected learning documents. These remain retrieval hints, not answer evidence.
    document_languages = set()
    for document in ordered_documents:
        stored_language = (document.source_language or "").lower().split("-", 1)[0]
        if stored_language not in {"", "auto", "unknown"} and getattr(document, "language_confidence", None) is None:
            document_languages.add(stored_language)
        else:
            detected = await asyncio.to_thread(
                detect_document_language,
                newspaper_text_by_document[str(document.id)],
            )
            if detected.get("language"):
                document_languages.add(str(detected["language"]).lower())
    if question_language in LOCAL_TRANSLATION_LANGUAGES:
        for document_language in document_languages:
            if (
                question_language == document_language
                or document_language not in LOCAL_TRANSLATION_LANGUAGES
                or document_language in {"", "auto", "unknown"}
            ):
                continue
            try:
                translated_query = await local_translate_text(
                    payload.question,
                    question_language,
                    document_language,
                )
                if translated_query.strip():
                    retrieval_queries.append(translated_query)
            except LocalTranslationError:
                # Keep the original query; translation is a supplementary recall aid.
                pass
    retrieval_query = " ".join(retrieval_queries).strip()
    evidence_documents: list[EvidenceDocument] = []
    for document in ordered_documents:
        # Search only classified editorial text. Advertisements, classifieds,
        # captions and ambiguous blocks are never passed to the news assistant.
        evidence_documents.append(
            EvidenceDocument(
                document_id=str(document.id),
                document_name=document.original_filename,
                text=newspaper_text_by_document[str(document.id)],
            )
        )
    evidence = await asyncio.to_thread(
        retrieve_evidence_across_documents,
        evidence_documents,
        retrieval_query,
        page_ranges=page_ranges,
        limit=8,
    )
    web_results: list[dict[str, str]] = []
    web_search_error = None
    if should_search_web(payload.question):
        try:
            web_results = await search_web(payload.question, limit=5)
        except WebSearchError as exc:
            web_search_error = str(exc)
            logger.warning("learning_web_search_unavailable")

    if not evidence and not web_results:
        return LearningChatResponse(
            answer=_learning_abstention(response_language),
            sources=[],
            model="BharatVoice newspaper retrieval",
            grounded=True,
            claims_verified=False,
            response_language=response_language,
        )

    evidence_parts: list[str] = []
    for item in evidence:
        document_label = re.sub(r"[\r\n\[\]]", " ", item.document_name or "newspaper").strip()[:255]
        page_label = f" [Page {item.page_number}]" if item.page_number else ""
        evidence_kind = (
            "Unverified visual model interpretation — check the original page"
            if "[VISUAL MODEL INTERPRETATION" in item.text
            else "Newspaper article"
        )
        evidence_parts.append(
            f"[S{item.reference_id}] [{evidence_kind}: {document_label}]{page_label}\n{item.text}"
        )
    valid_citation_ids = {f"S{item.reference_id}" for item in evidence}
    for index, result in enumerate(web_results, 1):
        evidence_parts.append(
            f"[W{index}] [External web result: {result['title']}] "
            f"({result['url']})\n{result['snippet']}"
        )
        valid_citation_ids.add(f"W{index}")
    evidence_block = "\n\n".join(evidence_parts)
    history = [
        {"role": turn.role, "content": turn.content}
        for turn in payload.history[-6:]
    ]
    try:
        answer = await generate_grounded_answer(
            payload.question,
            response_language,
            evidence_block,
            history,
            max_tokens=1100,
        )
        verified_answer, verified_ids, all_claims_supported = await verify_grounded_answer(
            answer,
            evidence_block,
            valid_citation_ids,
        )
    except LocalLearningModelError as exc:
        logger.warning("local_learning_model_unavailable", error_type=type(exc).__name__)
        raise HTTPException(
            503,
            "The free local newspaper assistant model is not provisioned on this worker. "
            "Add a quantized GGUF model to private B2 storage and configure the local model settings.",
        ) from exc

    if not verified_answer:
        message = _learning_abstention(response_language)
        if web_search_error:
            message += " Public web search was also unavailable for this question."
        return LearningChatResponse(
            answer=message,
            sources=[],
            model="BharatVoice newspaper assistant + evidence review",
            grounded=True,
            claims_verified=False,
            response_language=response_language,
        )

    response_sources: list[LearningChatSource] = []
    for item in evidence:
        if f"S{item.reference_id}" not in verified_ids:
            continue
        response_sources.append(
            LearningChatSource(
                reference_id=item.reference_id,
                evidence_type=(
                    "visual" if "[VISUAL MODEL INTERPRETATION" in item.text else "text"
                ),
                document_id=item.document_id,
                document_name=item.document_name,
                page_number=item.page_number,
                excerpt=item.text[:650],
                chunk_id=item.chunk_id,
                score=item.score,
                retrieval_method=item.retrieval_method,
                bm25_score=item.bm25_score,
                dense_score=item.dense_score,
                reranker_score=item.reranker_score,
            )
        )
    for index, result in enumerate(web_results, 1):
        if f"W{index}" not in verified_ids:
            continue
        response_sources.append(
            LearningChatSource(
                reference_id=1000 + index,
                evidence_type="web",
                document_id=None,
                document_name=result["domain"],
                page_number=None,
                excerpt=result["snippet"][:650],
                chunk_id=f"web:{index}",
                score=0.0,
                retrieval_method="ddgs_public_web_search",
                bm25_score=0.0,
                dense_score=None,
                reranker_score=None,
                title=result["title"],
                url=result["url"],
            )
        )

    return LearningChatResponse(
        answer=verified_answer,
        sources=response_sources,
        model="Local GGUF newspaper assistant + second-pass evidence review",
        grounded=True,
        claims_verified=all_claims_supported,
        response_language=response_language,
    )


@router.post("/speech-to-text")
async def speech_to_text(
    file: UploadFile = File(...),
    language_code: str = Form(default="unknown"),
    mode: str = Form(default="transcribe"),
    speech_provider: str = Form(default="auto"),
    user: User = Depends(get_current_user),
):
    if mode not in {"transcribe", "translate"}:
        raise HTTPException(422, "mode must be 'transcribe' or 'translate'")
    data = await file.read(15 * 1024 * 1024 + 1)
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "Audio file exceeds the 15 MB upload limit")
    normalized_language = "unknown"
    effective_provider = speech_provider
    if language_code.strip().lower() != "unknown":
        short_code = language_code.strip().lower().replace("_", "-").split("-", 1)[0]
        if speech_provider in {"google", "sravaani"}:
            normalized_language = language_code
        elif short_code in SRAVAANI_LANGUAGE_CODES and short_code not in SPEECH_LANGUAGES and speech_provider == "auto":
            normalized_language = language_code
            effective_provider = "sravaani"
        else:
            try:
                normalized_language = SarvamClient.normalize_language(language_code)
            except SarvamProviderError as exc:
                raise HTTPException(422, str(exc)) from exc
            if normalized_language not in SPEECH_LANGUAGES:
                raise HTTPException(422, f"Speech recognition is not configured for '{language_code}'")
            normalized_language = LANGUAGE_CODES[normalized_language]
    return await _transcribe_audio(
        file.filename or "bharat-voice-recording",
        _normalize_audio_content_type(file.content_type),
        data,
        normalized_language,
        effective_provider,
        mode,
    )


@router.post("/speech-translate")
async def speech_translate(
    file: UploadFile = File(...),
    source_language: str = Form(default="unknown"),
    target_language: str = Form(...),
    speech_provider: str = Form(default="auto"),
    user: User = Depends(get_current_user),
):
    """Recognize speech with Saaras or Gemini, then translate through Sarvam Translate."""
    audio = await file.read(15 * 1024 * 1024 + 1)
    if len(audio) > 15 * 1024 * 1024:
        raise HTTPException(413, "Audio file exceeds the 15 MB upload limit")
    if not audio:
        raise HTTPException(422, "Audio file is empty")

    try:
        try:
            target = SarvamClient.normalize_language(target_language)
        except SarvamProviderError as exc:
            raise HTTPException(
                422,
                f"Translation is not configured for '{target_language}'. Choose a language supported by Sarvam Translate.",
            ) from exc
        if target not in TRANSLATION_LANGUAGES:
            raise HTTPException(422, f"Translation is not configured for '{target_language}'")
        requested_source = source_language.strip().lower()
        auto_detect = requested_source in {"", "auto", "unknown"}
        if not auto_detect:
            try:
                source = SarvamClient.normalize_language(requested_source)
            except SarvamProviderError as exc:
                raise HTTPException(
                    422,
                    f"Speech recognition may support '{source_language}', but Sarvam Translate does not. Use Transcribe mode for the original-language transcript.",
                ) from exc
            if source not in SPEECH_LANGUAGES or source not in TRANSLATION_LANGUAGES:
                raise HTTPException(422, f"Speech translation is not configured for '{source_language}'")
            speech_code = LANGUAGE_CODES[source]
        else:
            source = "unknown"
            speech_code = "unknown"

        recognition = await _transcribe_audio(
            file.filename or "bharat-voice-translation",
            _normalize_audio_content_type(file.content_type),
            audio,
            speech_code,
            speech_provider,
        )
        transcript = str(recognition.get("transcript") or "").strip()
        if not transcript:
            raise HTTPException(422, "No speech was recognised. Please try recording again.")

        detected_code = recognition.get("language_code")
        if auto_detect:
            if detected_code and str(detected_code).lower() not in {"unknown", "null"}:
                try:
                    source = SarvamClient.normalize_language(str(detected_code))
                except SarvamProviderError as exc:
                    raise HTTPException(
                        422,
                        f"Speech recognized '{detected_code}', but Sarvam Translate does not support that language yet. Switch to Transcribe mode to keep the original transcript.",
                    ) from exc
            else:
                prediction = await SarvamClient().detect_language(transcript)
                if prediction is None:
                    raise HTTPException(
                        422,
                        "The spoken language could not be identified reliably from the Saaras or SraVaani result. "
                        "Switch to Transcribe mode to keep the original transcript, or choose a Sarvam Translate-supported source language.",
                    )
                source = prediction[0]

        if source == "unknown" or source not in TRANSLATION_LANGUAGES:
            raise HTTPException(
                422,
                "The detected spoken language is not available for Sarvam Translate. "
                "The transcript is available in Transcribe mode, but this language pair "
                "does not yet have a translation route.",
            )
        if source == target:
            raise HTTPException(
                422,
                "The spoken language and target language are the same. Choose a different target language, or switch to Transcribe mode.",
            )

        translated_text = await SarvamClient().translate(transcript, source, target)
        return {
            "transcript": transcript,
            "translated_text": translated_text,
            "source_language": source,
            "target_language": target,
            "language_probability": recognition.get("language_probability"),
            "provider": f"{recognition.get('provider', 'Speech recognition')} + Sarvam Translate",
            "auto_detected": auto_detect,
        }
    except HTTPException:
        raise
    except (
        SarvamNotConfigured,
        SarvamProviderError,
        GoogleGeminiNotConfigured,
        GoogleGeminiProviderError,
        SraVaaniProviderError,
    ) as exc:
        raise _provider_http_error(exc) from exc


@router.post("/text-to-speech")
async def text_to_speech(
    payload: dict,
    user: User = Depends(get_current_user),
):
    text = payload.get("text")
    language = payload.get("language", "en")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(422, "text is required")
    if len(text) > 30000:
        raise HTTPException(413, "Text exceeds the 30,000-character read-aloud limit")

    try:
        audio = await SarvamClient().text_to_speech(text, str(language))
        provider = "Sarvam Bulbul v3"
    except (SarvamNotConfigured, SarvamProviderError) as sarvam_error:
        try:
            audio = await BodhanClient().text_to_speech(text, str(language))
            provider = "Bodhan Indic-Speak"
        except BodhanNotConfigured:
            logger.warning(
                "speech_synthesis_unavailable",
                primary_error_type=type(sarvam_error).__name__,
                fallback="not_configured",
            )
            if isinstance(sarvam_error, SarvamUnsupportedLanguage):
                detail = (
                    "The selected language is not supported by the configured speech provider, "
                    "and no compatible fallback is available."
                )
            else:
                detail = (
                    "Speech synthesis is not configured on this deployment. "
                    "Please contact the operator."
                )
            raise HTTPException(503, detail) from sarvam_error
        except BodhanProviderError as bodhan_error:
            logger.warning(
                "speech_synthesis_provider_failed",
                primary_error_type=type(sarvam_error).__name__,
                fallback_error_type=type(bodhan_error).__name__,
            )
            raise HTTPException(
                502,
                "Speech synthesis is temporarily unavailable. Please try again later.",
            ) from bodhan_error

    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store", "X-Speech-Provider": provider},
    )



@router.post("/math-to-speech")
async def math_to_speech(
    payload: MathToSpeechRequest,
    user: User = Depends(get_current_user),
):
    """Verbalize LaTeX notation before using the existing configured speech providers."""
    spoken_text = verbalize_latex(payload.latex)
    if not spoken_text.strip():
        raise HTTPException(422, "The formula does not contain readable mathematical notation.")

    response = await text_to_speech(
        {"text": spoken_text, "language": payload.language},
        user,
    )
    return Response(
        content=response.body,
        media_type=response.media_type or "audio/wav",
        headers={
            "Cache-Control": "no-store",
            "X-Speech-Provider": response.headers.get("X-Speech-Provider", "configured TTS provider"),
            "X-Math-Speech": "notation-aware",
        },
    )
