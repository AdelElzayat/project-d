import pytest

from contracts.tracking import Track
from contracts.zone_events import (
    AlertSeverity,
    EventType,
    LineGeometry,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)
from cvcore.rules import RuleEngine, evaluate_rules, reset_rules


def make_track(
    track_id: int,
    x: float = 10.0,
    y: float = 0.0,
    camera_id: str = "camera-1",
) -> Track:
    return Track(
        track_id=track_id,
        class_id=0,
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
    enabled: bool = True,
) -> ZoneConfig:
    return ZoneConfig(
        zone_id=zone_id,
        camera_id=camera_id,
        name=zone_id,
        geometry=geometry,
        rule_type=rule_type,
        enabled=enabled,
        threshold=threshold,
        cooldown_ms=cooldown_ms,
    )


def rectangle() -> PolygonGeometry:
    return PolygonGeometry(points=[(0, 0), (100, 0), (100, 100), (0, 100)])


def test_restricted_zone_emits_alert_for_track_inside_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=0)

    alerts = engine.evaluate([make_track(1)], [zone], timestamp=0)

    assert len(alerts) == 1
    assert alerts[0].camera_id == "camera-1"
    assert alerts[0].payload.rule_type == RuleType.ZONE_ENTRY
    assert alerts[0].payload.event_type == EventType.ENTERED_ZONE
    assert alerts[0].payload.track_id == 1
    assert alerts[0].payload.zone_id == "zone-1"
    assert alerts[0].payload.source == "rule_engine"


def test_zone_exit_rule_alerts_after_track_leaves_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_EXIT, rectangle(), cooldown_ms=0)

    assert engine.evaluate([make_track(1)], [zone], timestamp=0) == []
    exited = engine.evaluate(
        [make_track(1, x=200, y=200)], [zone], timestamp=1
    )

    assert len(exited) == 1
    assert exited[0].payload.event_type == EventType.EXITED_ZONE
    assert exited[0].payload.track_id == 1


def test_occupancy_threshold_uses_count_alert_path():
    engine = RuleEngine()
    zone = make_zone(
        RuleType.OCCUPANCY_THRESHOLD, rectangle(), threshold=1, cooldown_ms=0
    )

    alerts = engine.evaluate(
        [make_track(1), make_track(2)], [zone], timestamp=0
    )

    assert len(alerts) == 1
    assert alerts[0].payload.rule_type == RuleType.OCCUPANCY_THRESHOLD
    assert alerts[0].payload.event_type == EventType.COUNT_INCREMENT
    assert alerts[0].payload.value == 2


def test_unusual_count_rule_emits_count_alert():
    engine = RuleEngine()
    zone = make_zone(
        RuleType.UNUSUAL_COUNT, rectangle(), threshold=1, cooldown_ms=0
    )

    alerts = engine.evaluate(
        [make_track(1), make_track(2)], [zone], timestamp=0
    )

    assert len(alerts) == 1
    alert = alerts[0].payload
    assert alert.rule_type == RuleType.UNUSUAL_COUNT
    assert alert.event_type == EventType.COUNT_INCREMENT
    assert alert.value == 2
    assert alert.threshold == 1
    assert alert.track_id is None
    assert alert.metadata == {}


def test_alert_severity_can_be_configured_through_rule_metadata():
    engine = RuleEngine()
    zone = make_zone(
        RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=0
    ).model_copy(update={"metadata": {"severity": "critical"}})

    alerts = engine.evaluate([make_track(1)], [zone], timestamp=0)

    assert len(alerts) == 1
    assert alerts[0].payload.severity == AlertSeverity.CRITICAL


def test_in_zone_rule_is_treated_as_restricted_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.IN_ZONE, rectangle(), cooldown_ms=0)

    alerts = engine.evaluate([make_track(1)], [zone], timestamp=0)

    assert len(alerts) == 1
    assert alerts[0].payload.rule_type == RuleType.IN_ZONE
    assert alerts[0].payload.event_type == EventType.ENTERED_ZONE


def test_restricted_zone_ignores_track_outside_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=0)

    alerts = engine.evaluate([make_track(1, x=200, y=200)], [zone], timestamp=0)

    assert alerts == []


def test_dwell_rule_alerts_only_after_threshold():
    engine = RuleEngine()
    zone = make_zone(RuleType.DWELL_TIME, rectangle(), threshold=5, cooldown_ms=0)

    first = engine.evaluate([make_track(1)], [zone], timestamp=0)
    second = engine.evaluate([make_track(1)], [zone], timestamp=4)
    third = engine.evaluate([make_track(1)], [zone], timestamp=5)

    assert first == []
    assert second == []
    assert len(third) == 1
    assert third[0].payload.event_type == EventType.DWELL_STARTED
    assert third[0].payload.value == 5
    assert third[0].payload.threshold == 5


def test_dwell_timer_restarts_after_track_leaves_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.DWELL_TIME, rectangle(), threshold=5, cooldown_ms=0)

    engine.evaluate([make_track(1)], [zone], timestamp=0)
    engine.evaluate([make_track(1, x=200, y=200)], [zone], timestamp=4)
    early = engine.evaluate([make_track(1)], [zone], timestamp=5)
    late = engine.evaluate([make_track(1)], [zone], timestamp=10)

    assert early == []
    assert len(late) == 1
    assert late[0].payload.value == 5


def test_dwell_alert_is_debounced_while_track_remains_in_zone():
    engine = RuleEngine()
    zone = make_zone(RuleType.DWELL_TIME, rectangle(), threshold=5, cooldown_ms=5000)

    before = engine.evaluate([make_track(1)], [zone], timestamp=0)
    triggered = engine.evaluate([make_track(1)], [zone], timestamp=5)
    suppressed = engine.evaluate([make_track(1)], [zone], timestamp=9)
    rearmed = engine.evaluate([make_track(1)], [zone], timestamp=10)

    assert before == []
    assert len(triggered) == 1
    assert triggered[0].payload.event_type == EventType.DWELL_STARTED
    assert suppressed == []
    assert len(rearmed) == 1
    assert rearmed[0].payload.value == 10


def test_count_rule_alerts_only_when_count_is_above_threshold():
    engine = RuleEngine()
    zone = make_zone(RuleType.COUNT_THRESHOLD, rectangle(), threshold=2, cooldown_ms=0)

    below = engine.evaluate([make_track(1), make_track(2)], [zone], timestamp=0)
    above = engine.evaluate(
        [make_track(1), make_track(2), make_track(3)], [zone], timestamp=1
    )

    assert below == []
    assert len(above) == 1
    assert above[0].payload.event_type == EventType.COUNT_INCREMENT
    assert above[0].payload.value == 3
    assert above[0].payload.threshold == 2
    assert above[0].payload.track_id is None


def test_count_rule_only_counts_tracks_on_the_rule_camera():
    engine = RuleEngine()
    zone = make_zone(RuleType.COUNT_THRESHOLD, rectangle(), threshold=2, cooldown_ms=0)
    tracks = [
        make_track(1),
        make_track(2, camera_id="camera-2"),
        make_track(3, camera_id="camera-2"),
    ]

    assert engine.evaluate(tracks, [zone], timestamp=0) == []


def test_count_alert_is_debounced_until_cooldown_elapses():
    engine = RuleEngine()
    zone = make_zone(RuleType.COUNT_THRESHOLD, rectangle(), threshold=1, cooldown_ms=5000)
    tracks = [make_track(1), make_track(2)]

    first = engine.evaluate(tracks, [zone], timestamp=0)
    suppressed = engine.evaluate(tracks, [zone], timestamp=4)
    rearmed = engine.evaluate(tracks, [zone], timestamp=5)

    assert len(first) == 1
    assert first[0].payload.event_type == EventType.COUNT_INCREMENT
    assert first[0].payload.value == 2
    assert suppressed == []
    assert len(rearmed) == 1


def test_debounce_suppresses_repeats_until_cooldown_elapses():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=5000)

    first = engine.evaluate([make_track(1)], [zone], timestamp=0)
    suppressed = engine.evaluate([make_track(1)], [zone], timestamp=4.999)
    rearmed = engine.evaluate([make_track(1)], [zone], timestamp=5)

    assert len(first) == 1
    assert suppressed == []
    assert len(rearmed) == 1


def test_default_rearm_is_sixty_seconds():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())

    assert len(engine.evaluate([make_track(1)], [zone], timestamp=0)) == 1
    assert engine.evaluate([make_track(1)], [zone], timestamp=59) == []
    assert len(engine.evaluate([make_track(1)], [zone], timestamp=60)) == 1


def test_custom_engine_rearm_seconds_is_used_without_zone_cooldown():
    engine = RuleEngine(rearm_seconds=2)
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle())

    assert len(engine.evaluate([make_track(1)], [zone], timestamp=0)) == 1
    assert engine.evaluate([make_track(1)], [zone], timestamp=1) == []
    assert len(engine.evaluate([make_track(1)], [zone], timestamp=2)) == 1


def test_zone_cooldown_overrides_engine_rearm_seconds():
    engine = RuleEngine(rearm_seconds=100)
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=1000)

    assert len(engine.evaluate([make_track(1)], [zone], timestamp=0)) == 1
    assert len(engine.evaluate([make_track(1)], [zone], timestamp=1)) == 1


def test_debounce_is_isolated_by_rule_camera_and_track():
    engine = RuleEngine()
    zones = [
        make_zone(RuleType.ZONE_ENTRY, rectangle(), zone_id="zone-1"),
        make_zone(RuleType.ZONE_ENTRY, rectangle(), zone_id="zone-2"),
        make_zone(RuleType.ZONE_ENTRY, rectangle(), zone_id="zone-3", camera_id="camera-2"),
    ]
    tracks = [
        make_track(1),
        make_track(2),
        make_track(1, camera_id="camera-2"),
    ]

    first = engine.evaluate(tracks, zones, timestamp=0)
    second = engine.evaluate(tracks, zones, timestamp=1)

    assert len(first) == 5
    assert second == []


def test_disabled_and_unsupported_rules_are_ignored():
    engine = RuleEngine()
    disabled = make_zone(
        RuleType.ZONE_ENTRY, rectangle(), zone_id="disabled", enabled=False
    )
    unsupported = make_zone(
        RuleType.LINE_CROSSING,
        LineGeometry(points=((0, 0), (100, 100))),
        zone_id="unsupported",
    )

    assert engine.evaluate([make_track(1)], [disabled, unsupported], timestamp=0) == []


def test_reset_clears_debounce_and_dwell_state():
    engine = RuleEngine()
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=5000)

    assert len(engine.evaluate([make_track(1)], [zone], timestamp=0)) == 1
    assert engine.evaluate([make_track(1)], [zone], timestamp=1) == []
    engine.reset()
    assert len(engine.evaluate([make_track(1)], [zone], timestamp=1)) == 1


def test_module_level_function_uses_shared_state_and_reset_rules_clears_it():
    zone = make_zone(RuleType.ZONE_ENTRY, rectangle(), cooldown_ms=5000)
    reset_rules()

    first = evaluate_rules([make_track(1)], [zone], timestamp=0)
    suppressed = evaluate_rules([make_track(1)], [zone], timestamp=1)
    reset_rules()
    rearmed = evaluate_rules([make_track(1)], [zone], timestamp=1)

    assert len(first) == 1
    assert suppressed == []
    assert len(rearmed) == 1


def test_rejects_duplicate_track_identity():
    engine = RuleEngine()

    with pytest.raises(ValueError):
        engine.evaluate([make_track(1), make_track(1)], [], timestamp=0)


def test_rejects_non_finite_bbox_and_negative_timestamp():
    engine = RuleEngine()
    track = make_track(1)
    invalid_track = track.model_copy(update={"bbox": (0.0, 0.0, float("nan"), 20.0)})

    with pytest.raises(ValueError):
        engine.evaluate([invalid_track], [], timestamp=0)
    with pytest.raises(ValueError):
        engine.evaluate([track], [], timestamp=-1)


def test_rejects_negative_rearm_seconds():
    with pytest.raises(ValueError):
        RuleEngine(rearm_seconds=-1)


def test_speed_limit_rule_alerts_when_track_exceeds_threshold():
    engine = RuleEngine()
    zone = make_zone(
        RuleType.SPEED_LIMIT, rectangle(), threshold=30.0, cooldown_ms=0
    )

    alerts = engine.evaluate(
        [make_track(1)],
        [zone],
        timestamp=0,
        track_speeds={("camera-1", 1): 42.5},
    )

    assert len(alerts) == 1
    alert = alerts[0].payload
    assert alert.rule_type == RuleType.SPEED_LIMIT
    assert alert.event_type == EventType.SPEED_LIMIT_EXCEEDED
    assert alert.track_id == 1
    assert alert.value == pytest.approx(42.5)
    assert alert.threshold == 30.0
    assert "estimated at 42.5 km/h" in alert.description
    assert "reached" not in alert.description


def test_speed_limit_rule_ignores_tracks_below_threshold_or_outside_zone():
    engine = RuleEngine()
    zone = make_zone(
        RuleType.SPEED_LIMIT, rectangle(), threshold=30.0, cooldown_ms=0
    )

    below = engine.evaluate(
        [make_track(1)],
        [zone],
        timestamp=0,
        track_speeds={("camera-1", 1): 25.0},
    )
    outside = engine.evaluate(
        [make_track(1, x=200, y=200)],
        [zone],
        timestamp=1,
        track_speeds={("camera-1", 1): 45.0},
    )

    assert below == []
    assert outside == []
