from cvcore.tracking.interface import Tracker
from contracts.tracking import FrameResult


class DummyTracker:
    def update(self, detections: list[dict]) -> FrameResult:
        return FrameResult(frame_id=1, timestamp=0.0, tracks=[])

    def reset(self) -> None:
        pass


def test_tracker_interface():
    tracker = DummyTracker()

    result = tracker.update([])

    assert isinstance(result, FrameResult)
    assert result.tracks == []

    tracker.reset()
    