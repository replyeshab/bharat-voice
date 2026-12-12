"""Best-effort mapping from captured-audio offsets to a browser media clock.

The mapper deliberately refuses to interpolate across seeks, extrapolate beyond
observed samples, or present audio offsets as video timestamps.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

MAX_TIMELINE_SECONDS = 24 * 60 * 60
MAX_PLAYBACK_RATE = 16.0
MAX_SAMPLE_GAP_SECONDS = 2.0
NEAREST_SAMPLE_TOLERANCE_SECONDS = 0.85
EXACT_SAMPLE_TOLERANCE_SECONDS = 0.04


def _finite_number(value: object, *, minimum: float, maximum: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < minimum or number > maximum:
        return None
    return number


def normalize_media_clock_sample(payload: object) -> dict | None:
    """Validate a media-clock control message before keeping it in session memory."""
    if not isinstance(payload, Mapping):
        return None

    audio_offset = _finite_number(
        payload.get("audio_offset_s"), minimum=0.0, maximum=MAX_TIMELINE_SECONDS
    )
    video_time = _finite_number(
        payload.get("video_time_s"), minimum=0.0, maximum=MAX_TIMELINE_SECONDS
    )
    playback_rate = _finite_number(
        payload.get("playback_rate"), minimum=0.01, maximum=MAX_PLAYBACK_RATE
    )
    epoch = payload.get("timeline_epoch")
    paused = payload.get("paused")

    if (
        audio_offset is None
        or video_time is None
        or playback_rate is None
        or isinstance(epoch, bool)
        or not isinstance(epoch, int)
        or epoch < 0
        or epoch > 2**31 - 1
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


def _map_audio_point(samples: Sequence[Mapping], audio_time: float) -> tuple[float, int, str] | None:
    valid = []
    for sample in samples:
        normalized = normalize_media_clock_sample(sample)
        if normalized is not None:
            valid.append(normalized)
    if not valid:
        return None

    valid.sort(key=lambda item: item["audio_offset_s"])

    exact = [
        sample for sample in valid
        if abs(sample["audio_offset_s"] - audio_time) <= EXACT_SAMPLE_TOLERANCE_SECONDS
    ]
    if exact:
        # Prefer the most recently observed item at an identical offset.
        chosen = exact[-1]
        return chosen["video_time_s"], chosen["timeline_epoch"], "nearest_sample"

    before = None
    after = None
    for sample in valid:
        offset = sample["audio_offset_s"]
        if offset < audio_time:
            before = sample
        elif offset > audio_time:
            after = sample
            break

    if before and after:
        # A seek creates a hard boundary. Do not "rescue" a point inside that
        # gap with a nearby sample from either side of the discontinuity.
        if before["timeline_epoch"] != after["timeline_epoch"]:
            return None
        gap = after["audio_offset_s"] - before["audio_offset_s"]
        if 0 < gap <= MAX_SAMPLE_GAP_SECONDS:
            ratio = (audio_time - before["audio_offset_s"]) / gap
            video_time = before["video_time_s"] + (
                after["video_time_s"] - before["video_time_s"]
            ) * ratio
            if math.isfinite(video_time) and video_time >= 0:
                return video_time, before["timeline_epoch"], "interpolated"

    nearest = min(valid, key=lambda item: abs(item["audio_offset_s"] - audio_time))
    distance = abs(nearest["audio_offset_s"] - audio_time)
    if distance <= NEAREST_SAMPLE_TOLERANCE_SECONDS:
        return nearest["video_time_s"], nearest["timeline_epoch"], "nearest_sample"
    return None


def map_audio_range_to_video_time(
    samples: Sequence[Mapping],
    audio_start_s: object,
    audio_end_s: object,
) -> tuple[float, float, str] | None:
    """Map an STT audio range to video time only when both ends are trustworthy."""
    start = _finite_number(audio_start_s, minimum=0.0, maximum=MAX_TIMELINE_SECONDS)
    end = _finite_number(audio_end_s, minimum=0.0, maximum=MAX_TIMELINE_SECONDS)
    if start is None or end is None or end < start:
        return None

    mapped_start = _map_audio_point(samples, start)
    mapped_end = _map_audio_point(samples, end)
    if mapped_start is None or mapped_end is None:
        return None

    video_start, start_epoch, start_method = mapped_start
    video_end, end_epoch, end_method = mapped_end
    if start_epoch != end_epoch or video_end < video_start:
        return None

    if start_method == end_method:
        method = start_method
    else:
        method = "mixed"
    return video_start, video_end, method
