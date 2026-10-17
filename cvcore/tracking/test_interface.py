from contracts.tracking import FrameResult


class DummyTracker:
    def update(self, detections: list[dict], *, camera_id: str) -> FrameResult:
        return FrameResult(frame_id=1, timestamp=0.0, tracks=[], camera_id=camera_id)

    def reset(self) -> None:
        pass


def test_tracker_interface():
    tracker = DummyTracker()

    result = tracker.update([], camera_id="cam-01")

    assert isinstance(result, FrameResult)
    assert result.tracks == []

    tracker.reset()
    