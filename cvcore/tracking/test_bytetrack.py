import pytest

from contracts.tracking import FrameResult
from cvcore.tracking.bytetrack import ByteTracker


def test_persistent_ids_across_frames():
    tracker = ByteTracker(track_thresh=0.5, frame_rate=10.0)
    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    second = tracker.update(
        [{"bbox": (12.0, 10.0, 52.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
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
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.05, "class_id": 0}],
        camera_id="cam-01",
    )
    assert result.tracks == []


@pytest.mark.parametrize("class_id", [-1, -0.5])
def test_negative_class_id_detection_is_ignored(class_id):
    tracker = ByteTracker(track_thresh=0.5)

    result = tracker.update(
        [
            {
                "bbox": (10.0, 10.0, 50.0, 50.0),
                "confidence": 0.9,
                "class_id": class_id,
            }
        ],
        camera_id="cam-01",
    )

    assert result.tracks == []


def test_lost_track_recovered_with_low_score_detection():
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1, max_time_lost=5)
    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    track_id = first.tracks[0].track_id
    second = tracker.update(
        [{"bbox": (11.0, 10.0, 51.0, 50.0), "confidence": 0.2, "class_id": 0}],
        camera_id="cam-01",
    )
    assert len(second.tracks) == 1
    assert second.tracks[0].track_id == track_id


def test_new_object_gets_new_id():
    tracker = ByteTracker(track_thresh=0.5)
    tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    result = tracker.update(
        [
            {"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0},
            {"bbox": (200.0, 200.0, 260.0, 260.0), "confidence": 0.9, "class_id": 0},
        ],
        camera_id="cam-01",
    )
    assert sorted(track.track_id for track in result.tracks) == [1, 2]


def test_reset_clears_state():
    tracker = ByteTracker(track_thresh=0.5)
    tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    tracker.reset()
    result = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    assert result.frame_id == 1
    assert [track.track_id for track in result.tracks] == [1]

    
def test_lost_track_recovered_after_missing_frame():
    tracker = ByteTracker(track_thresh=0.5, max_time_lost=5)

    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    track_id = first.tracks[0].track_id

    missing = tracker.update([], camera_id="cam-01")

    recovered = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )

    assert missing.tracks == []
    assert len(recovered.tracks) == 1
    assert recovered.tracks[0].track_id == track_id


def test_lost_track_is_removed_after_timeout():
    tracker = ByteTracker(track_thresh=0.5, max_time_lost=2)

    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    track_id = first.tracks[0].track_id

    tracker.update([], camera_id="cam-01")
    tracker.update([], camera_id="cam-01")
    tracker.update([], camera_id="cam-01")

    assert all(track.track_id != track_id for track in tracker._lost)
    assert any(track.track_id == track_id for track in tracker._removed)


def test_persistent_id_during_gradual_movement():
    tracker = ByteTracker(
        track_thresh=0.5,
        match_thresh=0.3,
        max_time_lost=40,
        frame_rate=10.0,
    )

    track_ids = []

    for x in range(10, 61, 5):
        result = tracker.update(
            [
                {
                    "bbox": (float(x), 10.0, float(x + 40), 50.0),
                    "confidence": 0.9,
                    "class_id": 0,
                }
            ],
            camera_id="cam-01",
        )
        assert len(result.tracks) == 1
        track_ids.append(result.tracks[0].track_id)

    assert len(set(track_ids)) == 1


def test_persistent_id_during_fast_movement():
    tracker = ByteTracker(
        track_thresh=0.5,
        match_thresh=0.3,
        max_time_lost=40,
        frame_rate=10.0,
    )

    track_ids = []

    for x in (10, 20, 30, 40, 50, 60):
        result = tracker.update(
            [
                {
                    "bbox": (
                        float(x),
                        10.0,
                        float(x + 40),
                        50.0,
                    ),
                    "confidence": 0.9,
                    "class_id": 0,
                }
            ],
            camera_id="cam-01",
        )
        assert len(result.tracks) == 1
        track_ids.append(result.tracks[0].track_id)

    assert len(set(track_ids)) == 1


def test_persistent_id_when_detection_moves_beyond_overlap():
    tracker = ByteTracker(
        track_thresh=0.5,
        match_thresh=0.3,
        max_time_lost=40,
        frame_rate=10.0,
    )

    first = tracker.update(
        [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )
    track_id = first.tracks[0].track_id

    second = tracker.update(
        [{"bbox": (35.0, 10.0, 75.0, 50.0), "confidence": 0.9, "class_id": 0}],
        camera_id="cam-01",
    )

    assert len(second.tracks) == 1
    assert second.tracks[0].track_id == track_id


def test_match_thresh_rejects_low_overlap_association():
    def ids_after_move(match_thresh):
        tracker = ByteTracker(
            track_thresh=0.5,
            match_thresh=match_thresh,
            max_time_lost=40,
            frame_rate=10.0,
        )
        first = tracker.update(
            [{"bbox": (10.0, 10.0, 50.0, 50.0), "confidence": 0.9, "class_id": 0}],
            camera_id="cam-01",
        )
        second = tracker.update(
            [{"bbox": (35.0, 10.0, 75.0, 50.0), "confidence": 0.9, "class_id": 0}],
            camera_id="cam-01",
        )
        assert len(first.tracks) == 1
        assert len(second.tracks) == 1
        return first.tracks[0].track_id, second.tracks[0].track_id

    assert ids_after_move(0.4) == (1, 1)
    assert ids_after_move(0.95) == (1, 2)
