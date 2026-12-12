"""Persistent learning APIs for live browser-video transcripts."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.entities import (
    User,
    VideoTranscriptSegment,
    VideoTranscriptSession,
)
from app.services.education_summarizer import (
    MAX_SUMMARY_INPUT_CHARS,
    summarize_educational_content,
)
from app.services.sarvam import SarvamClient, SarvamNotConfigured, SarvamProviderError

router = APIRouter(prefix="/video-sessions", tags=["video learning"])

SUMMARY_LANGUAGES = {"en", "hi", "bn", "mr", "te", "ta", "gu", "kn", "ml", "or", "pa"}


class VideoSummaryRequest(BaseModel):
    summary_style: Literal["quick", "detailed", "exam"] = "detailed"
    response_language: str = Field(default="en", min_length=2, max_length=12)


def _timestamp(seconds: float | None) -> str | None:
    if seconds is None or seconds < 0:
        return None
    value = int(seconds)
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _session_summary(session: VideoTranscriptSession, segment_count: int) -> dict:
    return {
        "id": str(session.id),
        "source_title": session.source_title or "Untitled video lesson",
        "source_language": session.source_language,
        "target_language": session.target_language,
        "status": session.status,
        "started_at": session.started_at.isoformat(),
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "segment_count": segment_count,
    }


async def _owned_session(
    session_id: UUID,
    user: User,
    db: AsyncSession,
) -> VideoTranscriptSession:
    session = await db.scalar(
        select(VideoTranscriptSession).where(
            VideoTranscriptSession.id == session_id,
            VideoTranscriptSession.user_id == user.id,
        )
    )
    if not session:
        raise HTTPException(404, "Video transcript session not found.")
    return session


@router.get("")
async def list_video_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    counts = (
        select(
            VideoTranscriptSegment.session_id.label("session_id"),
            func.count(VideoTranscriptSegment.id).label("segment_count"),
        )
        .where(VideoTranscriptSegment.user_id == user.id)
        .group_by(VideoTranscriptSegment.session_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                VideoTranscriptSession,
                func.coalesce(counts.c.segment_count, 0).label("segment_count"),
            )
            .outerjoin(counts, counts.c.session_id == VideoTranscriptSession.id)
            .where(VideoTranscriptSession.user_id == user.id)
            .order_by(desc(VideoTranscriptSession.started_at))
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return {
        "items": [_session_summary(session, int(count)) for session, count in rows],
        "limit": limit,
        "offset": offset,
    }


@router.get("/{session_id}")
async def get_video_session(
    session_id: UUID,
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _owned_session(session_id, user, db)
    count = await db.scalar(
        select(func.count(VideoTranscriptSegment.id)).where(
            VideoTranscriptSegment.session_id == session.id,
            VideoTranscriptSegment.user_id == user.id,
        )
    )
    segments = (
        await db.scalars(
            select(VideoTranscriptSegment)
            .where(
                VideoTranscriptSegment.session_id == session.id,
                VideoTranscriptSegment.user_id == user.id,
            )
            .order_by(VideoTranscriptSegment.sequence_index)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return {
        **_session_summary(session, int(count or 0)),
        "segments": [
            {
                "id": str(segment.id),
                "sequence_index": segment.sequence_index,
                "source_language": segment.source_language,
                "target_language": segment.target_language,
                "source_text": segment.source_text,
                "translated_text": segment.translated_text,
                "audio_start_s": segment.audio_start_s,
                "audio_end_s": segment.audio_end_s,
                "audio_start": _timestamp(segment.audio_start_s),
                "audio_end": _timestamp(segment.audio_end_s),
            }
            for segment in segments
        ],
        "limit": limit,
        "offset": offset,
        "timestamp_note": (
            "Times are relative to the captured audio session. They are not guaranteed "
            "to match the video's exact media clock because live voice-over is segment-based."
        ),
    }


@router.post("/{session_id}/summary")
async def summarize_video_session(
    session_id: UUID,
    payload: VideoSummaryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _owned_session(session_id, user, db)
    if not settings.sarvam_ready:
        raise HTTPException(503, "SARVAM_API_KEY is required for video summaries.")

    total_segments = await db.scalar(
        select(func.count(VideoTranscriptSegment.id)).where(
            VideoTranscriptSegment.session_id == session.id,
            VideoTranscriptSegment.user_id == user.id,
        )
    )
    if int(total_segments or 0) > 2000:
        raise HTTPException(
            413,
            "This video summary is limited to 2,000 transcript segments. Split the lesson into shorter sessions.",
        )
    segments = (
        await db.scalars(
            select(VideoTranscriptSegment)
            .where(
                VideoTranscriptSegment.session_id == session.id,
                VideoTranscriptSegment.user_id == user.id,
            )
            .order_by(VideoTranscriptSegment.sequence_index)
            .limit(2000)
        )
    ).all()
    if not segments:
        raise HTTPException(409, "This video session does not have any saved transcript segments.")

    normalized_language = payload.response_language.lower().split("-", 1)[0]
    if normalized_language not in SUMMARY_LANGUAGES:
        raise HTTPException(422, "Choose one of the supported study-summary languages.")

    source_parts: list[str] = []
    timestamp_map: list[dict] = []
    for index, segment in enumerate(segments, start=1):
        start = _timestamp(segment.audio_start_s) or "unknown"
        end = _timestamp(segment.audio_end_s) or "unknown"
        source_parts.append(
            f"--- Page {index} ---\n"
            f"[Audio time {start}–{end}] {segment.source_text}"
        )
        timestamp_map.append({
            "reference": index,
            "segment_id": str(segment.id),
            "audio_start": start,
            "audio_end": end,
        })

    source_text = "\n\n".join(source_parts)
    if len(source_text) > MAX_SUMMARY_INPUT_CHARS:
        raise HTTPException(
            413,
            "This transcript is too long for one summary. Use a shorter session or split it into sections.",
        )

    try:
        summary = await summarize_educational_content(
            source_text,
            style=payload.summary_style,
            response_language=normalized_language,
            client=SarvamClient(),
        )
    except (SarvamNotConfigured, SarvamProviderError) as exc:
        raise HTTPException(503, str(exc)[:300]) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return {
        "session_id": str(session.id),
        "source_title": session.source_title or "Untitled video lesson",
        "summary": summary,
        "summary_style": payload.summary_style,
        "response_language": normalized_language,
        "segments_processed": len(segments),
        "characters_processed": len(source_text),
        "reference_timestamps": timestamp_map,
        "timestamp_note": (
            "References use captured-audio offsets. They are useful transcript anchors, "
            "not frame-accurate video seek positions."
        ),
    }


@router.delete("/{session_id}", status_code=204)
async def delete_video_session(
    session_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _owned_session(session_id, user, db)
    await db.delete(session)
    await db.commit()
