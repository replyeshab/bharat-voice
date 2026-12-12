"""Best-effort mapping from streamed audio offsets to the source video clock.

A mapping is only returned when nearby samples belong to the same uninterrupted
timeline epoch. Seeking starts a new epoch, preventing interpolation across a seek.
Returned values are estimates, not frame-accurate synchronization guarantees.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

MAX_MEDIA_TIME_S = 24 * 60 * 60
MAX_INTERPOLATION_GAP_S = 2.5
MAX_NEAREST_DISTANCE_S = 0.75


def _finite_nonnegative(value: Any, *, maximum: float = MAX_MEDIA_TIME_S) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0 or number > maximum:
        return None
    return number


def normalize_media_clock_sample(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Validate the client-supplied audio/video clock anchor."""
    audio_offset = _finite_nonnegative(payload.get("audio_offset_s"))
    video_time = _finite_nonnegative(payload.get("video_time_s"))
    playback_rate = _finite_nonnegative(payload.get("playback_rate"), maximum=16)
    epoch = payload.get("timeline_epoch")
    paused = payload.get("paused")
    if (
        audio_offset is None
        or video_time is None
        or playback_rate is None
        or playback_rate <= 0
        or isinstance(epoch, bool)
        or not isinstance(epoch, int)
        or epoch < 0
        or epoch > 1_000_000
        or not isinstance(paused, bool)
    ):
        return None
    return {
        "audio_offset_s": audio_offset,
        "video_time_s": video_time,
        "playback_rate": playback_rate,
        "paused": paused,
        "timeline_epoch": epoch,
    }


def map_audio_offset_to_video_time(
    samples: Sequence[Mapping[str, Any]],
    audio_offset_s: float | None,
) -> tuple[float, int, str] | None:
    """Map an audio-relative provider timestamp to a sampled video clock.

    Returns (video_time_s, timeline_epoch, method) where method is 'interpolated'
    or 'nearest'. Samples from different seek epochs are never interpolated.
    """
    target = _finite_nonnegative(audio_offset_s)
    if target is None:
        return None

    valid = [
        sample for raw in samples
        if (sample := normalize_media_clock_sample(raw)) is not None
    ]
    if not valid:
        return None
    valid.sort(key=lambda item: item["audio_offset_s"])

    before_candidates = [item for item in valid if item["audio_offset_s"] <= target]
    after_candidates = [item for item in valid if item["audio_offset_s"] >= target]
    before = before_candidates[-1] if before_candidates else None
    after = after_candidates[0] if after_candidates else None

    if before and after:
        same_epoch = before["timeline_epoch"] == after["timeline_epoch"]
        # A target bracketed by samples from different seek epochs is
        # ambiguous; never use the nearest fallback from either side.
        if not same_epoch:
            return None
        gap = after["audio_offset_s"] - before["audio_offset_s"]
        if 0 < gap <= MAX_INTERPOLATION_GAP_S:
            ratio = (target - before["audio_offset_s"]) / gap
            mapped = (
                before["video_time_s"]
                + ratio * (after["video_time_s"] - before["video_time_s"])
            )
            if math.isfinite(mapped) and mapped >= 0:
                return mapped, before["timeline_epoch"], "interpolated"
        if math.isclose(gap, 0.0, abs_tol=1e-6) and same_epoch:
            return after["video_time_s"], after["timeline_epoch"], "nearest"

    nearest = min(
        valid,
        key=lambda item: abs(item["audio_offset_s"] - target),
    )
    distance = abs(nearest["audio_offset_s"] - target)
    if distance <= MAX_NEAREST_DISTANCE_S:
        return nearest["video_time_s"], nearest["timeline_epoch"], "nearest"
    return None


def map_audio_range_to_video_time(
    samples: Sequence[Mapping[str, Any]],
    audio_start_s: float | None,
    audio_end_s: float | None,
) -> tuple[float, float, str] | None:
    """Map both boundaries only when they belong to one seek epoch and are ordered."""
    start = map_audio_offset_to_video_time(samples, audio_start_s)
    end = map_audio_offset_to_video_time(samples, audio_end_s)
    if not start or not end or start[1] != end[1] or end[0] < start[0]:
        return None
    method = "interpolated" if start[2] == "interpolated" or end[2] == "interpolated" else "nearest"
    return start[0], end[0], method
