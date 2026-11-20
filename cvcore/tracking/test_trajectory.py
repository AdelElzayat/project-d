import math

import pytest

from contracts.tracking import Track
from cvcore.tracking.trajectory import (
    TrajectoryHistory,
    bbox_reference_point,
    displacement,
    euclidean_distance,
    path_length,
    simplify_trajectory,
)


def make_track(track_id, x1, y1, x2, y2):
    return Track(
        track_id=track_id,
        class_id=0,
        confidence=0.9,
        bbox=(float(x1), float(y1), float(x2), float(y2)),
        camera_id="cam-01",
    )


def test_bottom_center_reference_point():
    assert bbox_reference_point((10.0, 10.0, 50.0, 60.0)) == (30.0, 60.0)


def test_centroid_reference_point():
    assert bbox_reference_point((10.0, 10.0, 50.0, 60.0), "centroid") == (30.0, 35.0)


def test_reference_point_rejects_bad_bbox():
    with pytest.raises(ValueError):
        bbox_reference_point((50.0, 10.0, 10.0, 60.0))


def test_euclidean_distance():
    assert euclidean_distance((0.0, 0.0), (3.0, 4.0)) == pytest.approx(5.0)


def test_path_length_and_displacement():
    assert path_length([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)]) == pytest.approx(7.0)
    assert displacement([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)]) == pytest.approx(5.0)
    assert path_length([(1.0, 1.0)]) == 0.0
    assert displacement([]) == 0.0


def test_history_is_bounded_per_track():
    history = TrajectoryHistory(max_length=3)
    for index in range(5):
        history.update(1, (float(index), 0.0))
    assert history.history(1) == [(2.0, 0.0), (3.0, 0.0), (4.0, 0.0)]


def test_history_tracks_reference_points_per_track_id():
    history = TrajectoryHistory(max_length=10)
    history.add_tracks([make_track(1, 10.0, 10.0, 50.0, 60.0)])
    history.add_tracks([make_track(1, 14.0, 10.0, 54.0, 60.0)])
    history.add_tracks([make_track(2, 100.0, 100.0, 140.0, 160.0)])
    assert history.history(1) == [(30.0, 60.0), (34.0, 60.0)]
    assert history.history(2) == [(120.0, 160.0)]
    assert history.last(1) == (34.0, 60.0)
    assert history.last(99) is None
    assert history.track_ids() == [1, 2]


def test_history_distances_on_synthetic_motion():
    history = TrajectoryHistory(max_length=10)
    for index in range(5):
        box = (10.0 + 4.0 * index, 10.0, 50.0 + 4.0 * index, 60.0)
        history.add_tracks([make_track(7, *box)])
    assert history.path_length(7) == pytest.approx(16.0)
    assert history.displacement(7) == pytest.approx(16.0)


def test_history_prune_and_reset():
    history = TrajectoryHistory(max_length=10)
    history.update(1, (0.0, 0.0))
    history.update(2, (1.0, 1.0))
    history.prune([2])
    assert history.track_ids() == [2]
    assert history.history(1) == []
    assert math.isnan(history.path_length(99)) is False
    assert history.path_length(99) == 0.0
    history.reset()
    assert history.track_ids() == []


def test_simplify_trajectory_removes_collinear_and_duplicate_points():
    assert simplify_trajectory([(0, 0), (1, 0), (2, 0), (3, 0)]) == [
        (0.0, 0.0),
        (3.0, 0.0),
    ]
    assert simplify_trajectory([(1, 1), (1, 1), (2, 2)]) == [
        (1.0, 1.0),
        (2.0, 2.0),
    ]


def test_simplify_trajectory_keeps_sharp_turns():
    assert simplify_trajectory([(0, 0), (5, 0), (5, 5)], tolerance=1.0) == [
        (0.0, 0.0),
        (5.0, 0.0),
        (5.0, 5.0),
    ]


def test_simplify_trajectory_downsamples_to_max_points():
    points = [(float(index), float(index % 2) * 10) for index in range(21)]
    simplified = simplify_trajectory(points, tolerance=0.0, max_points=5)

    assert len(simplified) == 5
    assert simplified[0] == points[0]
    assert simplified[-1] == points[-1]


@pytest.mark.parametrize(
    ("tolerance", "max_points"),
    [(-1.0, 12), (float("nan"), 12), (float("inf"), 12), (2.0, 1)],
)
def test_simplify_trajectory_rejects_invalid_options(tolerance, max_points):
    with pytest.raises(ValueError):
        simplify_trajectory(
            [(0, 0), (1, 1)], tolerance=tolerance, max_points=max_points
        )
