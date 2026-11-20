from pathlib import Path

import numpy as np
import pytest

from contracts.tracking import Track
from cv_worker.speed_calibration import (
    SpeedCalibration,
    SpeedEstimate,
    SpeedEstimator,
    estimate_homography,
    load_calibration,
)

CONFIG_PATH = Path(__file__).parent / "config" / "speed_calibration.json"


def make_calibration(cut_if_behind=False):
    return SpeedCalibration(
        calibration_id="test-calibration",
        camera_id="cam-01",
        image_width=768,
        image_height=432,
        fps=10.0,
        homography=((0.1, 0.0, 0.0), (0.0, 0.1, 0.0), (0.0, 0.0, 1.0)),
        reference_pixels=((0.0, 0.0), (700.0, 0.0), (700.0, 400.0), (0.0, 400.0)),
        cut_if_behind=cut_if_behind,
    )


def make_track(track_id, x, y=200.0):
    return Track(
        track_id=track_id,
        class_id=0,
        confidence=0.9,
        bbox=(x, y - 100.0, x + 20.0, y),
        camera_id="cam-01",
    )


def test_load_calibration_maps_pixels_to_ground():
    calibration = load_calibration(CONFIG_PATH)

    assert calibration.calibration_id == "sample-scene-ground-plane"
    assert calibration.image_width == 768
    assert calibration.image_height == 432
    assert calibration.cut_if_behind is True
    assert calibration.to_ground((100.0, 400.0)) == pytest.approx((0.0, 0.0))
    assert calibration.to_ground((668.0, 400.0)) == pytest.approx((12.0, 0.0))
    assert calibration.to_ground((248.0, 250.0)) == pytest.approx((0.0, 24.0))
    assert calibration.is_behind((384.0, 300.0)) is False
    assert calibration.is_behind((10.0, 10.0)) is True


def test_estimate_homography_from_reference_points():
    points = [
        {"pixel": [100.0, 400.0], "world": [0.0, 0.0]},
        {"pixel": [668.0, 400.0], "world": [12.0, 0.0]},
        {"pixel": [520.0, 250.0], "world": [12.0, 24.0]},
        {"pixel": [248.0, 250.0], "world": [0.0, 24.0]},
    ]

    homography = estimate_homography(points)

    assert homography.shape == (3, 3)
    ground = homography @ np.array([520.0, 250.0, 1.0])
    ground = ground / ground[2]
    assert ground[:2] == pytest.approx((12.0, 24.0))


def test_estimator_reports_pixel_and_real_world_speed_separately():
    estimator = SpeedEstimator(make_calibration())
    estimates = []

    for index in range(6):
        estimates = estimator.update(
            [make_track(1, 100.0 + index * 10.0)],
            timestamp=index * 0.1,
            frame=index,
        )

    assert len(estimates) == 1
    estimate = estimates[0]
    assert estimate.pixel_speed_px_s == pytest.approx(100.0)
    assert estimate.real_speed_kph == pytest.approx(36.0)
    assert estimate.window_frames == 5
    assert "est." in estimate.pixel_label
    assert "px/s" in estimate.pixel_label
    assert "est." in estimate.real_label
    assert "km/h" in estimate.real_label


def test_worker_draws_pixel_and_real_world_labels_separately(monkeypatch):
    from cv_worker import worker

    labels = []
    monkeypatch.setattr(
        worker.cv2,
        "putText",
        lambda frame, text, *args, **kwargs: labels.append(text),
    )
    estimate = SpeedEstimate(
        track_id=1,
        camera_id="cam-01",
        frame=1,
        pixel_speed_px_s=100.0,
        real_speed_kph=36.0,
        window_frames=5,
        calibration_id="test-calibration",
    )

    worker.draw_speeds(np.zeros((432, 768, 3), dtype=np.uint8), [make_track(1, 100.0)], [estimate])

    assert labels.count("est. pixel speed: 100 px/s") == 2
    assert labels.count("est. real-world speed: 36.0 km/h") == 2


def test_estimator_cuts_speed_when_reference_point_is_behind():
    estimator = SpeedEstimator(make_calibration(cut_if_behind=True))
    estimates = []

    for index in range(6):
        estimates = estimator.update(
            [make_track(1, 800.0 + index * 10.0)],
            timestamp=index * 0.1,
            frame=index,
        )

    assert estimates == []


def test_estimator_resets_after_motion_gap():
    estimator = SpeedEstimator(make_calibration())

    for index in range(5):
        estimator.update([make_track(1, 100.0 + index * 10.0)], timestamp=index * 0.1)
    estimates = estimator.update([make_track(1, 600.0)], timestamp=9.0, frame=9)

    assert estimates == []


def test_calibration_skips_points_behind_the_camera_plane():
    calibration = SpeedCalibration(
        calibration_id="behind-camera",
        camera_id="cam-01",
        image_width=768,
        image_height=432,
        fps=10.0,
        homography=((0.1, 0.0, 0.0), (0.0, 0.1, 0.0), (-0.01, 0.0, 1.0)),
    )

    assert calibration.to_ground((200.0, 200.0)) is None
