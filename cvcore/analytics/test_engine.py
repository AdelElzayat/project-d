import pytest
from pydantic import ValidationError

from contracts.analytics import MovementDirection
from contracts.tracking import Track
from cvcore.analytics import AnalyticsEngine


def make_track(
    track_id: int,
    class_id: int = 0,
    x: float = 0.0,
    y: float = 0.0,
    camera_id: str = "camera-1",
) -> Track:
    return Track(
        track_id=track_id,
        class_id=class_id,
        confidence=0.9,
        bbox=(x, y, x + 10.0, y + 20.0),
        camera_id=camera_id,
    )


def test_track_contract_rejects_negative_class_id():
    with pytest.raises(ValidationError):
        make_track(1, class_id=-1)


def test_counts_current_tracks_and_cumulative_unique_tracks_by_class():
    engine = AnalyticsEngine()
    first = engine.process(
        [make_track(1), make_track(2), make_track(3, class_id=2)]
    )
    second = engine.process([make_track(1), make_track(4, class_id=2)])

    assert first.current_counts == {0: 2, 2: 1}
    assert first.total_unique_counts == {0: 2, 2: 1}
    assert second.current_counts == {0: 1, 2: 1}
    assert second.total_unique_counts == {0: 2, 2: 2}


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (10.0, 0.0, MovementDirection.RIGHT),
        (10.0, 10.0, MovementDirection.DOWN_RIGHT),
        (0.0, 10.0, MovementDirection.DOWN),
        (-10.0, 10.0, MovementDirection.DOWN_LEFT),
        (-10.0, 0.0, MovementDirection.LEFT),
        (-10.0, -10.0, MovementDirection.UP_LEFT),
        (0.0, -10.0, MovementDirection.UP),
        (10.0, -10.0, MovementDirection.UP_RIGHT),
    ],
)
def test_eight_way_image_space_direction(x, y, expected):
    engine = AnalyticsEngine(min_movement_px=0)
    engine.process([make_track(1)])

    result = engine.process([make_track(1, x=x, y=y)])

    assert result.movements[0].direction == expected


def test_first_observation_and_small_movement_directions():
    engine = AnalyticsEngine(min_movement_px=2)

    first = engine.process([make_track(1)])
    second = engine.process([make_track(1, x=1.0)])
    third = engine.process([make_track(1, x=4.0)])

    assert first.movements[0].direction == MovementDirection.UNKNOWN
    assert second.movements[0].direction == MovementDirection.STATIONARY
    assert third.movements[0].direction == MovementDirection.RIGHT


def test_zero_displacement_is_stationary_with_zero_threshold():
    engine = AnalyticsEngine(min_movement_px=0)
    engine.process([make_track(1)])

    result = engine.process([make_track(1)])

    assert result.movements[0].direction == MovementDirection.STATIONARY


def test_same_track_id_on_different_cameras_is_a_distinct_unique_track():
    engine = AnalyticsEngine()

    result = engine.process(
        [make_track(1), make_track(1, camera_id="camera-2")]
    )

    assert result.current_counts == {0: 2}
    assert result.total_unique_counts == {0: 2}
    assert len(result.movements) == 2


def test_empty_frame_has_no_current_counts_but_keeps_unique_totals():
    engine = AnalyticsEngine()
    engine.process([make_track(1)])

    result = engine.process([])

    assert result.current_counts == {}
    assert result.total_unique_counts == {0: 1}
    assert result.movements == []


def test_reset_starts_a_new_unique_count_and_movement_session():
    engine = AnalyticsEngine()
    engine.process([make_track(1)])

    engine.reset()
    result = engine.process([make_track(1)])

    assert result.total_unique_counts == {0: 1}
    assert result.movements[0].direction == MovementDirection.UNKNOWN


def test_duplicate_track_in_frame_is_rejected_without_state_changes():
    engine = AnalyticsEngine()
    track = make_track(1)

    with pytest.raises(ValueError, match="only once per frame"):
        engine.process([track, track])

    result = engine.process([track])
    assert result.total_unique_counts == {0: 1}
    assert result.movements[0].direction == MovementDirection.UNKNOWN


def test_class_change_for_existing_track_is_rejected_without_state_changes():
    engine = AnalyticsEngine()
    engine.process([make_track(1)])

    with pytest.raises(ValueError, match="class_id cannot change"):
        engine.process([make_track(1, class_id=1, x=10.0)])

    result = engine.process([make_track(1, x=10.0)])
    assert result.total_unique_counts == {0: 1}
    assert result.movements[0].direction == MovementDirection.RIGHT


@pytest.mark.parametrize("threshold", [-1, float("nan"), float("inf")])
def test_invalid_movement_threshold_is_rejected(threshold):
    with pytest.raises(ValueError, match="finite non-negative"):
        AnalyticsEngine(min_movement_px=threshold)
