import pytest
from pydantic import ValidationError

from contracts.analytics import TrackMovement
from contracts.detection import Detection
from contracts.tracking import FrameResult, Track
from contracts.zone_events import (
    ALERT_RULE_TYPES,
    Alert,
    Event,
    EventType,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)


def test_detection_requires_camera_id():
    with pytest.raises(ValidationError):
        Detection(class_id=0, confidence=0.9, bbox=(0.0, 0.0, 10.0, 10.0), camera_id="")
    assert Detection(
        class_id=0, confidence=0.9, bbox=(0.0, 0.0, 10.0, 10.0), camera_id="cam-01"
    ).camera_id == "cam-01"


def test_track_and_frame_result_require_camera_id():
    with pytest.raises(ValidationError):
        Track(track_id=1, class_id=0, confidence=0.9, bbox=(0.0, 0.0, 10.0, 10.0))
    with pytest.raises(ValidationError):
        Track(
            track_id=1,
            class_id=0,
            confidence=0.9,
            bbox=(0.0, 0.0, 10.0, 10.0),
            camera_id="",
        )
    with pytest.raises(ValidationError):
        FrameResult(frame_id=1, timestamp=0.0, tracks=[])
    with pytest.raises(ValidationError):
        FrameResult(frame_id=1, timestamp=0.0, tracks=[], camera_id="")
    frame = FrameResult(
        frame_id=1,
        timestamp=0.0,
        tracks=[
            Track(
                track_id=1,
                class_id=0,
                confidence=0.9,
                bbox=(0.0, 0.0, 10.0, 10.0),
                camera_id="cam-01",
            )
        ],
        camera_id="cam-01",
    )
    assert frame.tracks[0].camera_id == "cam-01"


def test_track_movement_requires_camera_id():
    with pytest.raises(ValidationError):
        TrackMovement(track_id=1, class_id=0, direction="unknown", camera_id="")
    assert (
        TrackMovement(
            track_id=1, class_id=0, direction="unknown", camera_id="cam-01"
        ).camera_id
        == "cam-01"
    )


def test_unusual_count_is_an_alert_rule_with_a_required_threshold():
    assert RuleType.UNUSUAL_COUNT in ALERT_RULE_TYPES
    zone = ZoneConfig(
        zone_id="zone-1",
        camera_id="cam-01",
        name="Unusual count",
        geometry=PolygonGeometry(points=[(0, 0), (10, 0), (10, 10), (0, 10)]),
        rule_type=RuleType.UNUSUAL_COUNT,
        threshold=2,
    )
    assert zone.threshold == 2
    with pytest.raises(ValidationError):
        ZoneConfig.model_validate({**zone.model_dump(), "threshold": None})


def test_event_and_alert_require_camera_id():
    event_payload = {
        "event_id": "evt-1",
        "event_type": "track_created",
        "track_id": 1,
    }
    alert_payload = {
        "alert_id": "alert-1",
        "rule_type": "line_crossing",
        "event_type": "line_crossed",
        "title": "title",
        "description": "description",
    }
    with pytest.raises(ValidationError):
        Event(camera_id="", payload=event_payload)
    with pytest.raises(ValidationError):
        Alert(camera_id="", payload=alert_payload)
    assert (
        Event(camera_id="cam-01", payload=event_payload).camera_id == "cam-01"
    )
    assert (
        Alert(camera_id="cam-01", payload=alert_payload).camera_id == "cam-01"
    )


def test_event_validates_required_payload_fields_and_enums():
    with pytest.raises(ValidationError):
        Event(camera_id="cam-01", payload={"event_type": "track_created"})
    with pytest.raises(ValidationError):
        Event(
            camera_id="cam-01",
            payload={"event_id": "evt-1", "event_type": "unknown_event"},
        )
    with pytest.raises(ValidationError):
        Event(
            camera_id="cam-01",
            payload={"event_id": "", "event_type": "track_created"},
        )


def test_event_validates_optional_payload_constraints():
    base_payload = {"event_id": "evt-1", "event_type": "line_crossed"}
    for invalid_fields in (
        {"class_id": -1},
        {"confidence": 1.1},
        {"confidence": -0.1},
        {"bbox": [5, 0, 4, 10]},
        {"bbox": [0, 0, float("inf"), 10]},
        {"point": {"x": -1, "y": 5}},
    ):
        with pytest.raises(ValidationError):
            Event(camera_id="cam-01", payload={**base_payload, **invalid_fields})


def test_event_round_trips_complete_message_and_defaults():
    message = {
        "type": "event",
        "camera_id": "cam-01",
        "timestamp": "2026-10-10T20:00:00Z",
        "payload": {
            "event_id": "evt-0172",
            "event_type": "line_crossed",
            "zone_id": "zone-entry",
            "rule_type": "line_crossing",
            "track_id": 42,
            "class_id": 0,
            "confidence": 0.93,
            "bbox": [10, 10, 50, 50],
            "point": {"x": 30, "y": 50},
            "metadata": {"direction": "in"},
        },
    }

    event = Event.model_validate(message)
    assert event.type == "event"
    assert event.payload.event_type == EventType.LINE_CROSSED
    assert event.payload.rule_type == RuleType.LINE_CROSSING
    assert event.payload.point.x == 30
    assert event.payload.metadata == {"direction": "in"}
    assert Event.model_validate_json(event.model_dump_json()) == event

    minimal = Event(
        camera_id="cam-01",
        payload={"event_id": "evt-2", "event_type": "track_created"},
    )
    assert minimal.payload.metadata == {}
    assert minimal.payload.zone_id is None


def test_event_round_trips_trajectory_and_validates_points():
    payload = {
        "event_id": "evt-3",
        "event_type": "line_crossed",
        "trajectory": [{"x": 10, "y": 20}, {"x": 30, "y": 40}],
    }

    event = Event(camera_id="cam-01", payload=payload)
    minimal = Event(
        camera_id="cam-01",
        payload={"event_id": "evt-4", "event_type": "track_created"},
    )

    assert minimal.payload.trajectory is None
    assert [(point.x, point.y) for point in event.payload.trajectory] == [
        (10.0, 20.0),
        (30.0, 40.0),
    ]
    assert Event.model_validate_json(event.model_dump_json()) == event
    with pytest.raises(ValidationError):
        Event(
            camera_id="cam-01",
            payload={**payload, "trajectory": [{"x": -1, "y": 20}]},
        )
