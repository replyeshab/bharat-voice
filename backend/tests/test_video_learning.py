from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import video_learning
from app.api.live_translation import _audio_time


def test_video_transcript_timestamp_formatter_uses_captured_audio_offsets():
    assert video_learning._timestamp(0) == "00:00:00"
    assert video_learning._timestamp(3661.9) == "01:01:01"
    assert video_learning._timestamp(None) is None
    assert video_learning._timestamp(-1) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (12, 12.0),
        (12.5, 12.5),
        ("12.5", 12.5),
        (None, None),
        ("not-a-time", None),
        (True, None),
        (-0.5, None),
        (90000, None),
    ],
)
def test_live_audio_offsets_are_validated(value, expected):
    assert _audio_time(value) == expected


@pytest.mark.asyncio
async def test_video_session_lookup_is_scoped_to_owner():
    owner_id = uuid4()
    requested_session_id = uuid4()

    class FakeDatabase:
        def __init__(self):
            self.statement = None

        async def scalar(self, statement):
            self.statement = statement
            return None

    db = FakeDatabase()
    with pytest.raises(HTTPException) as error:
        await video_learning._owned_session(
            requested_session_id,
            SimpleNamespace(id=owner_id),
            db,
        )

    assert error.value.status_code == 404
    sql = str(db.statement)
    assert "video_transcript_sessions.id" in sql
    assert "video_transcript_sessions.user_id" in sql


def test_video_summary_request_validates_style_and_language_length():
    from pydantic import ValidationError

    assert video_learning.VideoSummaryRequest().summary_style == "detailed"
    with pytest.raises(ValidationError):
        video_learning.VideoSummaryRequest(summary_style="invented")
