import pytest

from app.services.video_clock import (
    map_audio_offset_to_video_time,
    map_audio_range_to_video_time,
    normalize_media_clock_sample,
)


def sample(audio, video, epoch=0, paused=False, rate=1.0):
    return {
        "audio_offset_s": audio,
        "video_time_s": video,
        "playback_rate": rate,
        "paused": paused,
        "timeline_epoch": epoch,
    }


def test_video_clock_sample_rejects_invalid_values():
    assert normalize_media_clock_sample(sample(1.0, 2.0))
    assert normalize_media_clock_sample(sample(-1.0, 2.0)) is None
    assert normalize_media_clock_sample(sample(1.0, float("nan"))) is None
    assert normalize_media_clock_sample({**sample(1.0, 2.0), "paused": "false"}) is None


def test_video_clock_interpolates_inside_one_seek_epoch():
    samples = [sample(0.0, 10.0), sample(2.0, 14.0)]

    mapped = map_audio_offset_to_video_time(samples, 1.0)

    assert mapped == pytest.approx((12.0, 0, "interpolated"))


def test_video_clock_keeps_video_time_constant_while_paused():
    samples = [sample(4.0, 40.0, paused=True), sample(6.0, 40.0, paused=True)]

    mapped = map_audio_offset_to_video_time(samples, 5.0)

    assert mapped == pytest.approx((40.0, 0, "interpolated"))


def test_video_clock_never_interpolates_across_seek_epochs():
    samples = [sample(0.0, 15.0, epoch=0), sample(2.0, 80.0, epoch=1)]

    assert map_audio_offset_to_video_time(samples, 1.0) is None


def test_video_clock_uses_nearest_anchor_only_inside_tolerance():
    samples = [sample(0.0, 20.0)]

    assert map_audio_offset_to_video_time(samples, 0.5) == pytest.approx((20.0, 0, "nearest"))
    assert map_audio_offset_to_video_time(samples, 2.0) is None


def test_video_clock_maps_segment_range_only_when_both_bounds_share_epoch():
    samples = [sample(0.0, 5.0), sample(2.0, 7.0)]

    mapped = map_audio_range_to_video_time(samples, 0.5, 1.5)

    assert mapped == pytest.approx((5.5, 6.5, "interpolated"))


def test_video_clock_rejects_a_segment_that_crosses_seek_epoch():
    samples = [
        sample(0.0, 5.0, epoch=0),
        sample(1.0, 6.0, epoch=0),
        sample(2.0, 90.0, epoch=1),
        sample(3.0, 91.0, epoch=1),
    ]

    assert map_audio_range_to_video_time(samples, 0.5, 2.5) is None
