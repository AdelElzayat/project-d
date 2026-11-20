import pytest
from pydantic import ValidationError

from contracts.analytics import MovementDirection
from contracts.tracking import Track
from contracts.zone_events import (
    EventType,
    LineGeometry,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)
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


def make_zone(
    rule_type: RuleType,
    geometry: LineGeometry | PolygonGeometry,
    *,
    zone_id: str = "zone-1",
    camera_id: str = "camera-1",
    threshold: float | None = None,
    cooldown_ms: int | None = None,
) -> ZoneConfig:
    return ZoneConfig(
        zone_id=zone_id,
        camera_id=camera_id,
        name=zone_id,
        geometry=geometry,
        rule_type=rule_type,
        threshold=threshold,
        cooldown_ms=cooldown_ms,
    )


def rectangle() -> PolygonGeometry:
    return PolygonGeometry(
        points=[(0, 0), (100, 0), (100, 100), (0, 100)]
    )


def horizontal_line(direction: str = "both") -> LineGeometry:
    return LineGeometry(points=((0, 30), (100, 30)), direction=direction)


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


def test_line_crossing_emits_in_event_for_negative_to_positive_side():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    engine.process([make_track(1, y=0)], zones=[zone], timestamp=0)
    result = engine.process([make_track(1, y=20)], zones=[zone], timestamp=1)

    assert len(result.events) == 1
    event = result.events[0]
    assert event.payload.event_type == EventType.LINE_CROSSED
    assert event.payload.metadata["direction"] == "in"
    assert event.payload.rule_type == RuleType.LINE_CROSSING


def test_line_direction_filters_crossings_and_segment_must_be_intersected():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line("in"))

    engine.process([make_track(1, y=20)], zones=[zone], timestamp=0)
    out_result = engine.process([make_track(1, y=0)], zones=[zone], timestamp=1)
    assert out_result.events == []

    engine.process([make_track(2, x=200, y=0)], zones=[zone], timestamp=2)
    missed_segment = engine.process(
        [make_track(2, x=200, y=20)], zones=[zone], timestamp=3
    )
    assert missed_segment.events == []


def test_line_crossings_are_suppressed_during_grace_window_then_allowed():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    engine.process([make_track(1, y=0)], zones=[zone], timestamp=0)
    first = engine.process([make_track(1, y=20)], zones=[zone], timestamp=1)
    suppressed = engine.process([make_track(1, y=0)], zones=[zone], timestamp=2)
    allowed = engine.process([make_track(1, y=20)], zones=[zone], timestamp=6)

    assert len(first.events) == 1
    assert suppressed.events == []
    assert len(allowed.events) == 1


def test_line_cooldown_can_be_overridden_per_zone():
    engine = AnalyticsEngine()
    zone = make_zone(
        RuleType.LINE_CROSSING,
        horizontal_line(),
        cooldown_ms=1000,
    )

    engine.process([make_track(1, y=0)], zones=[zone], timestamp=0)
    engine.process([make_track(1, y=20)], zones=[zone], timestamp=1)
    result = engine.process([make_track(1, y=0)], zones=[zone], timestamp=2)

    assert len(result.events) == 1
    assert result.events[0].payload.metadata["direction"] == "out"
    assert result.events[0].payload.metadata["grace_window_ms"] == 1000


def test_zone_entry_and_exit_are_emitted_only_on_transitions():
    engine = AnalyticsEngine()
    entry_zone = make_zone(RuleType.ZONE_ENTRY, rectangle())
    exit_zone = make_zone(
        RuleType.ZONE_EXIT, rectangle(), zone_id="exit-zone"
    )
    zones = [entry_zone, exit_zone]

    first = engine.process([make_track(1, x=10, y=0)], zones=zones, timestamp=0)
    stable = engine.process([make_track(1, x=10, y=0)], zones=zones, timestamp=1)
    exited = engine.process([make_track(1, x=200, y=0)], zones=zones, timestamp=2)

    assert [event.payload.event_type for event in first.events] == [
        EventType.ENTERED_ZONE
    ]
    assert stable.events == []
    assert [event.payload.event_type for event in exited.events] == [
        EventType.EXITED_ZONE
    ]


def test_polygon_boundary_counts_as_inside_for_zone_entry():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())

    result = engine.process([make_track(1, x=0, y=0)], zones=[zone], timestamp=0)

    assert [event.payload.event_type for event in result.events] == [
        EventType.ENTERED_ZONE
    ]


def test_dwell_events_use_frame_time_and_emit_end_after_threshold():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.DWELL_TIME, rectangle(), threshold=2.0)

    before_threshold = engine.process(
        [make_track(1, x=10)], zones=[zone], timestamp=1
    )
    at_threshold = engine.process(
        [make_track(1, x=10)], zones=[zone], timestamp=3
    )
    ended = engine.process(
        [make_track(1, x=200)], zones=[zone], timestamp=5
    )

    assert before_threshold.events == []
    assert [event.payload.event_type for event in at_threshold.events] == [
        EventType.DWELL_STARTED
    ]
    assert at_threshold.events[0].payload.metadata["dwell_duration_seconds"] == 2
    assert [event.payload.event_type for event in ended.events] == [
        EventType.DWELL_ENDED
    ]
    assert ended.events[0].payload.metadata["dwell_duration_seconds"] == 4


def test_dwell_below_threshold_emits_no_events_on_exit():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.DWELL_TIME, rectangle(), threshold=5.0)

    engine.process([make_track(1, x=10)], zones=[zone], timestamp=1)
    result = engine.process(
        [make_track(1, x=200)], zones=[zone], timestamp=3
    )

    assert result.events == []


def test_events_are_isolated_by_camera_and_reset_clears_rule_state():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())
    other_camera_zone = make_zone(
        RuleType.ZONE_ENTRY, rectangle(), camera_id="camera-2"
    )

    result = engine.process(
        [
            make_track(1, x=10, camera_id="camera-1"),
            make_track(1, x=10, camera_id="camera-2"),
        ],
        zones=[zone, other_camera_zone],
        timestamp=0,
    )
    assert len(result.events) == 2

    engine.reset()
    reset_result = engine.process(
        [make_track(1, x=10)], zones=[zone], timestamp=0
    )
    assert len(reset_result.events) == 1


def test_unsupported_enabled_rule_is_rejected_explicitly():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.IN_ZONE, rectangle())

    with pytest.raises(ValueError, match="not supported"):
        engine.process([make_track(1)], zones=[zone], timestamp=0)


def test_rule_timestamps_must_not_move_backwards():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())
    engine.process([make_track(1)], zones=[zone], timestamp=2)

    with pytest.raises(ValueError, match="must not move backwards"):
        engine.process([make_track(1)], zones=[zone], timestamp=1)


def test_events_attach_simplified_trajectory_of_the_event_track():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    engine.process([make_track(1, y=0)], zones=[zone], timestamp=0)
    result = engine.process([make_track(1, y=20)], zones=[zone], timestamp=1)

    assert len(result.events) == 1
    trajectory = result.events[0].payload.trajectory
    assert [(point.x, point.y) for point in trajectory] == [
        (5.0, 20.0),
        (5.0, 40.0),
    ]


def test_event_trajectory_is_bounded_by_max_points():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    for frame in range(30):
        y = 2 if frame % 2 == 0 else 6
        engine.process([make_track(1, x=frame, y=y)], zones=[zone], timestamp=frame)
    result = engine.process([make_track(1, x=30, y=20)], zones=[zone], timestamp=30)

    assert len(result.events) == 1
    trajectory = result.events[0].payload.trajectory
    assert len(trajectory) == 12
    assert (trajectory[0].x, trajectory[0].y) == (5.0, 22.0)
    assert (trajectory[-1].x, trajectory[-1].y) == (35.0, 40.0)


def test_reset_clears_trajectory_state():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    engine.process([make_track(1, y=0)], zones=[zone], timestamp=0)
    engine.process([make_track(1, y=20)], zones=[zone], timestamp=1)
    engine.reset()

    engine.process([make_track(1, y=20)], zones=[zone], timestamp=0)
    result = engine.process([make_track(1, y=0)], zones=[zone], timestamp=1)

    assert len(result.events) == 1
    trajectory = result.events[0].payload.trajectory
    assert [(point.x, point.y) for point in trajectory] == [
        (5.0, 40.0),
        (5.0, 20.0),
    ]


def test_zone_counts_are_grouped_by_class_and_camera():
    engine = AnalyticsEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())
    other_camera_zone = make_zone(
        RuleType.ZONE_ENTRY, rectangle(), zone_id="zone-2", camera_id="camera-2"
    )

    result = engine.process(
        [
            make_track(1, class_id=0, x=10),
            make_track(2, class_id=2, x=20),
            make_track(3, class_id=0, x=200),
            make_track(4, class_id=0, x=10, camera_id="camera-2"),
        ],
        zones=[zone, other_camera_zone],
        timestamp=0,
    )

    assert result.zone_counts == {"zone-1": {0: 1, 2: 1}, "zone-2": {0: 1}}


def test_zone_counts_are_empty_without_polygon_zones():
    engine = AnalyticsEngine()
    line_zone = make_zone(RuleType.LINE_CROSSING, horizontal_line())

    result = engine.process([make_track(1)], zones=[line_zone], timestamp=0)

    assert result.zone_counts == {}


def test_count_rule_emits_one_event_until_count_drops_below_threshold():
    engine = AnalyticsEngine()
    zone = make_zone(
        RuleType.COUNT_THRESHOLD, rectangle(), threshold=1, cooldown_ms=0
    )
    tracks = [make_track(1, x=10), make_track(2, class_id=2, x=20)]

    below = engine.process([tracks[0]], zones=[zone], timestamp=0)
    above = engine.process(tracks, zones=[zone], timestamp=1)
    repeated = engine.process(tracks, zones=[zone], timestamp=2)
    dropped = engine.process([tracks[0]], zones=[zone], timestamp=3)
    again = engine.process(tracks, zones=[zone], timestamp=4)

    assert below.events == []
    assert len(above.events) == 1
    event = above.events[0]
    assert event.payload.event_type == EventType.COUNT_INCREMENT
    assert event.payload.rule_type == RuleType.COUNT_THRESHOLD
    assert event.payload.zone_id == "zone-1"
    assert event.payload.metadata == {
        "count": 2,
        "threshold": 1.0,
        "class_counts": {0: 1, 2: 1},
    }
    assert repeated.events == []
    assert dropped.events == []
    assert len(again.events) == 1


def test_unusual_count_rule_emits_count_event_with_metadata():
    engine = AnalyticsEngine()
    zone = make_zone(
        RuleType.UNUSUAL_COUNT, rectangle(), threshold=1, cooldown_ms=0
    )

    result = engine.process(
        [make_track(1, x=10), make_track(2, class_id=2, x=20)],
        zones=[zone],
        timestamp=0,
    )

    assert len(result.events) == 1
    event = result.events[0]
    assert event.payload.event_type == EventType.COUNT_INCREMENT
    assert event.payload.rule_type == RuleType.UNUSUAL_COUNT
    assert event.payload.zone_id == "zone-1"
    assert event.payload.metadata == {
        "count": 2,
        "threshold": 1.0,
        "class_counts": {0: 1, 2: 1},
    }


def test_count_rule_supports_occupancy_threshold():
    engine = AnalyticsEngine()
    zone = make_zone(
        RuleType.OCCUPANCY_THRESHOLD, rectangle(), threshold=1, cooldown_ms=0
    )

    result = engine.process(
        [make_track(1, x=10), make_track(2, x=20)], zones=[zone], timestamp=0
    )

    assert len(result.events) == 1
    assert result.events[0].payload.rule_type == RuleType.OCCUPANCY_THRESHOLD
    assert result.events[0].payload.metadata["count"] == 2
