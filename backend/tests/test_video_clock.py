import pytest

from app.services.video_clock import (
    map_audio_range_to_video_time,
    normalize_media_clock_sample,
)


def sample(audio, video, *, epoch=0, rate=1.0, paused=False):
    return {
        "audio_offset_s": audio,
        "video_time_s": video,
        "playback_rate": rate,
        "paused": paused,
        "timeline_epoch": epoch,
    }


def test_normalize_media_clock_sample_accepts_valid_player_state():
    result = normalize_media_clock_sample(sample(2, 12, rate=1.5))
    assert result == {
        "audio_offset_s": 2.0,
        "video_time_s": 12.0,
        "playback_rate": 1.5,
        "paused": False,
        "timeline_epoch": 0,
    }


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        sample(float("nan"), 1),
        sample(1, float("inf")),
        sample(True, 1),
        sample(1, -1),
        {**sample(1, 1), "playback_rate": 0},
        {**sample(1, 1), "playback_rate": 99},
        {**sample(1, 1), "paused": "false"},
        {**sample(1, 1), "timeline_epoch": True},
        {**sample(1, 1), "timeline_epoch": -1},
    ],
)
def test_normalize_rejects_invalid_player_samples(payload):
    assert normalize_media_clock_sample(payload) is None


def test_audio_range_interpolates_player_time():
    mapped = map_audio_range_to_video_time(
        [sample(0, 10), sample(2, 14), sample(4, 18)],
        1,
        3,
    )
    assert mapped is not None
    assert mapped[:2] == pytest.approx((12.0, 16.0))
    assert mapped[2] == "interpolated"


def test_pause_is_mapped_without_advancing_video_time():
    mapped = map_audio_range_to_video_time(
        [sample(10, 42, paused=True), sample(11, 42, paused=True)],
        10.2,
        10.8,
    )
    assert mapped is not None
    assert mapped[:2] == pytest.approx((42.0, 42.0))
    assert mapped[2] == "interpolated"


def test_playback_rate_change_is_interpolated_from_observed_clock():
    mapped = map_audio_range_to_video_time(
        [sample(0, 0, rate=1.0), sample(1, 1.5, rate=1.5), sample(2, 3, rate=1.5)],
        0.5,
        1.5,
    )
    assert mapped is not None
    assert mapped[:2] == pytest.approx((0.75, 2.25))
    assert mapped[2] == "interpolated"


def test_seek_epoch_change_is_never_interpolated_across():
    samples = [sample(10, 50, epoch=0), sample(11, 5, epoch=1)]
    assert map_audio_range_to_video_time(samples, 10.5, 10.5) is None


def test_seek_epoch_change_prevents_range_spanning_old_and_new_timeline():
    samples = [
        sample(10, 50, epoch=0),
        sample(10.4, 50.4, epoch=0),
        sample(10.8, 5.0, epoch=1),
        sample(11.2, 5.4, epoch=1),
    ]
    assert map_audio_range_to_video_time(samples, 10.2, 11.0) is None


def test_nearest_sample_is_allowed_only_inside_small_tolerance():
    assert map_audio_range_to_video_time(
        [sample(5, 30)],
        5.1,
        5.2,
    ) == pytest.approx((30.0, 30.0, "nearest_sample"))
    assert map_audio_range_to_video_time(
        [sample(5, 30)],
        7,
        7.1,
    ) is None


def test_reversed_or_missing_audio_ranges_are_rejected():
    samples = [sample(1, 1), sample(2, 2)]
    assert map_audio_range_to_video_time(samples, 2, 1) is None
    assert map_audio_range_to_video_time(samples, None, 1) is None
