from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api import video_learning
from app.core import config


@pytest.mark.asyncio
async def test_video_chat_returns_only_verified_transcript_sources(monkeypatch):
    owner_id = uuid4()
    session_id = uuid4()
    segment_id = uuid4()
    session = SimpleNamespace(
        id=session_id,
        user_id=owner_id,
        source_title="Operating Systems lecture",
        target_language="bn",
        source_language="en",
        status="completed",
        started_at=SimpleNamespace(isoformat=lambda: "2026-12-12T10:00:00+00:00"),
        ended_at=None,
    )
    segment = SimpleNamespace(
        id=segment_id,
        session_id=session_id,
        user_id=owner_id,
        sequence_index=0,
        source_language="en",
        target_language="bn",
        source_text="A process is a program in execution.",
        translated_text="একটি প্রক্রিয়া হলো চলমান প্রোগ্রাম।",
        audio_start_s=12.0,
        audio_end_s=17.0,
        video_start_s=13.0,
        video_end_s=16.0,
        video_time_mapping="interpolated",
    )
    evidence = SimpleNamespace(
        reference_id=1,
        page_number=1,
        text="A process is a program in execution.",
        chunk_id=f"{session_id}:p1:c1",
        score=0.91,
        retrieval_method="bm25",
        bm25_score=2.4,
        dense_score=None,
        reranker_score=None,
    )

    class FakeDatabase:
        async def scalar(self, statement):
            return session

        async def scalars(self, statement):
            return SimpleNamespace(all=lambda: [segment])

    class FakeSarvam:
        async def translate(self, text, source, target):
            assert source == "en"
            assert target == "bn"
            return "প্রক্রিয়া কী?"

        async def chat_completion(self, messages, **kwargs):
            if kwargs.get("response_format") == {"type": "json_object"}:
                return '{"claims":[{"sentence_index":1,"supported":true,"source_ids":[1]}]}'
            return "A process is a program in execution [S1]."

    monkeypatch.setattr(config.settings, "sarvam_api_key", "test-sarvam-key")
    monkeypatch.setattr(video_learning, "SarvamClient", FakeSarvam)
    observed = {}

    def fake_retrieve(text, query, limit, *, source_id):
        observed["text"] = text
        observed["query"] = query
        observed["limit"] = limit
        observed["source_id"] = source_id
        return [evidence]

    monkeypatch.setattr(video_learning, "retrieve_evidence", fake_retrieve)

    result = await video_learning.chat_with_video_session(
        session_id,
        video_learning.VideoChatRequest(
            question="What is a process?",
            response_language="en",
        ),
        SimpleNamespace(id=owner_id),
        FakeDatabase(),
    )

    assert result["claims_verified"] is True
    assert result["grounded"] is True
    assert "[S1]" in result["answer"]
    assert result["sources"][0]["segment_id"] == str(segment_id)
    assert result["sources"][0]["audio_start"] == "00:00:12"
    assert result["sources"][0]["audio_end"] == "00:00:17"
    assert result["sources"][0]["video_start"] == "00:00:13"
    assert result["sources"][0]["video_end"] == "00:00:16"
    assert result["sources"][0]["video_time_mapping"] == "interpolated"
    assert "[Video time estimate 00:00:13–00:00:16]" in observed["text"]
    assert result["sources"][0]["rank"] == 1
    assert result["sources"][0]["chunk_id"] == f"{session_id}:p1:c1"
    assert result["sources"][0]["retrieval_method"] == "bm25"
    assert result["sources"][0]["score"] == 0.91
    assert observed["source_id"] == str(session_id)
    assert "একটি প্রক্রিয়া" in observed["text"]
    assert "প্রক্রিয়া কী?" in observed["query"]
    assert observed["limit"] == 8
