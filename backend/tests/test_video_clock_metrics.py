import pytest

from app.evaluation.video_clock_metrics import evaluate_video_clock


def test_video_clock_metrics_report_error_coverage_and_scenarios():
    report = evaluate_video_clock([
        {
            "scenario": "normal_playback",
            "expected_video_start_s": 10.0,
            "expected_video_end_s": 12.0,
            "predicted_video_start_s": 10.2,
            "predicted_video_end_s": 12.1,
        },
        {
            "scenario": "seek",
            "expected_video_start_s": 60.0,
            "expected_video_end_s": 62.0,
            "predicted_video_start_s": None,
            "predicted_video_end_s": None,
        },
    ])
    normal = report["by_scenario"]["normal_playback"]
    assert normal["coverage"] == 1.0
    assert normal["mean_absolute_error_s"] == pytest.approx(0.15)
    assert report["by_scenario"]["seek"]["coverage"] == 0.0


def test_video_clock_metrics_reject_invalid_ground_truth():
    with pytest.raises(ValueError, match="valid, ordered"):
        evaluate_video_clock([{
            "scenario": "bad",
            "expected_video_start_s": 8,
            "expected_video_end_s": 7,
            "predicted_video_start_s": 8,
            "predicted_video_end_s": 9,
        }])
