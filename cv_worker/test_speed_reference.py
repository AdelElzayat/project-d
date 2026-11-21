"""Known-reference-speed checks for the implemented speed estimator.

These tests exercise the validation method documented in
``docs/week5_speed_calibration.md``: a synthetic ground-plane motion at a known
speed is replayed through ``SpeedEstimator`` and the reported real-world speed
must agree with the reference within <=10% relative and <=1.5 km/h absolute.
"""

from __future__ import annotations

import pytest

from contracts.tracking import Track
from cv_worker.speed_calibration import SpeedCalibration, SpeedEstimator

_METRES_PER_PIXEL = 0.1
_SAMPLE_PERIOD_S = 0.1
_RELATIVE_TOLERANCE = 0.10
_ABSOLUTE_TOLERANCE_KPH = 1.5


def _calibration(metres_per_pixel: float = _METRES_PER_PIXEL) -> SpeedCalibration:
    scale = metres_per_pixel
    return SpeedCalibration(
        calibration_id="known-reference-check",
        camera_id="cam-01",
        image_width=768,
        image_height=432,
        fps=1.0 / _SAMPLE_PERIOD_S,
        homography=((scale, 0.0, 0.0), (0.0, scale, 0.0), (0.0, 0.0, 1.0)),
    )


def _track(frame: int, pixel_x: float) -> Track:
    return Track(
        track_id=1,
        class_id=2,
        confidence=0.95,
        bbox=(pixel_x, 100.0, pixel_x + 20.0, 200.0),
        camera_id="cam-01",
    )


def _estimate(known_speed_kph: float) -> float:
    """Replay six samples of straight-line motion at ``known_speed_kph``."""
    metres_per_second = known_speed_kph / 3.6
    pixels_per_second = metres_per_second / _METRES_PER_PIXEL
    pixels_per_step = pixels_per_second * _SAMPLE_PERIOD_S

    estimator = SpeedEstimator(_calibration())
    estimates = []
    for frame in range(6):
        estimates = estimator.update(
            [_track(frame, 100.0 + frame * pixels_per_step)],
            timestamp=frame * _SAMPLE_PERIOD_S,
            frame=frame,
        )

    assert len(estimates) == 1, "a five-sample window must produce one estimate"
    return estimates[0].real_speed_kph


@pytest.mark.parametrize("known_speed_kph", [5.0, 20.0, 45.0, 60.0])
def test_estimated_speed_matches_known_reference(known_speed_kph: float) -> None:
    estimated_kph = _estimate(known_speed_kph)
    absolute_error_kph = abs(estimated_kph - known_speed_kph)
    relative_error = absolute_error_kph / known_speed_kph

    assert estimated_kph == pytest.approx(known_speed_kph, rel=1e-6)
    assert absolute_error_kph <= _ABSOLUTE_TOLERANCE_KPH
    assert relative_error <= _RELATIVE_TOLERANCE


def test_reference_check_reports_out_of_tolerance_speed() -> None:
    """The harness must actually be able to detect a wrong-speed estimate."""
    estimated_kph = _estimate(20.0)
    relative_error = abs(estimated_kph - 45.0) / 45.0

    assert relative_error > _RELATIVE_TOLERANCE
