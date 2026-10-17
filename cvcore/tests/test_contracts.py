import pytest
from pydantic import ValidationError

from contracts.analytics import TrackMovement
from contracts.detection import Detection
from contracts.tracking import FrameResult, Track
from contracts.zone_events import Alert, Event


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
