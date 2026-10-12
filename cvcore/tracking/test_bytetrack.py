from contracts.tracking import FrameResult
from cvcore.tracking.bytetrack import ByteTracker


def test_persistent_ids_across_frames():
    tracker = ByteTracker(track_thresh=0.5, frame_rate=10.0)
    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    second = tracker.update(
        [{"bbox": (12.0, 10.0, 52.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    assert isinstance(first, FrameResult)
    assert isinstance(second, FrameResult)
    assert len(first.tracks) == 1
    assert len(second.tracks) == 1
    assert first.tracks[0].track_id == second.tracks[0].track_id
    assert second.frame_id == 2
    assert second.timestamp == 0.2


def test_low_score_detection_does_not_create_track():
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1)
    result = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.05, "class_id": 0}]
    )
    assert result.tracks == []


def test_lost_track_recovered_with_low_score_detection():
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1, max_time_lost=5)
    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    track_id = first.tracks[0].track_id
    second = tracker.update(
        [{"bbox": (11.0, 10.0, 51.0, 50.0), "confidence": 0.2, "class_id": 0}]
    )
    assert len(second.tracks) == 1
    assert second.tracks[0].track_id == track_id


def test_new_object_gets_new_id():
    tracker = ByteTracker(track_thresh=0.5)
    tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    result = tracker.update(
        [
            {"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0},
            {"bbox": (200.0, 200.0, 260.0, 260.0), "confidence": 0.9, "class_id": 0},
        ]
    )
    assert sorted(track.track_id for track in result.tracks) == [1, 2]


def test_reset_clears_state():
    tracker = ByteTracker(track_thresh=0.5)
    tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    tracker.reset()
    result = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}]
    )
    assert result.frame_id == 1
    assert [track.track_id for track in result.tracks] == [1]
