from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    original_filename: str
    content_type: str
    size_bytes: int
    ocr_mode: str
    page_count: int = 1
    status: str
    detected_language: str | None
    language_confidence: float | None
    error_message: str | None
    created_at: datetime
class JobResponse(BaseModel):
    id: str
    document_id: str
    job_type: str
    status: str
    attempts: int
    error_message: str | None
class TranslateRequest(BaseModel):
    # OCR stores up to 100,000 characters; the Sarvam client splits this into <=1,900-char requests.
    text: str = Field(min_length=1, max_length=100000)
    source_language: str = Field(min_length=2, max_length=12)
    target_language: str = Field(min_length=2, max_length=12)
    document_id: UUID | None = None
class TranslateResponse(BaseModel):
    translated_text: str
    provider: str
    source_language: str
    target_language: str
    translation_id: str | None = None
class TranslationHistoryItem(BaseModel):
    id: str
    document_id: str | None
    source_language: str
    target_language: str
    source_preview: str
    translated_preview: str
    provider: str
    created_at: datetime
class SummarizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100000)
    max_sentences: int = Field(default=3, ge=1, le=5)
    output_language: str | None = Field(default=None, min_length=2, max_length=40)
class SummarizeResponse(BaseModel):
    summary: str
    method: str
    is_extractive: bool = True
