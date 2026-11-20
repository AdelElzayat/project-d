from queue import Queue
from threading import Event

import numpy as np
import pytest

from contracts.tracking import Track
from cv_worker import frame_capture
from cv_worker.demo_alerts import DemoRestrictedZoneAlerts, demo_zone
from cv_worker.frame_capture import FrameCapture
from cvcore.analytics.engine import AnalyticsEngine


def test_slow_consumer_reads_latest_buffered_frames(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.touch()
    released = Event()

    class FakeCapture:
        def __init__(self):
            self.frames = iter(range(6))

        def open(self, _):
            return True

        def get(self, _):
            return 1000.0

        def read(self):
            index = next(self.frames, None)
            return index is not None, np.full((2, 2, 3), index or 0, dtype=np.uint8)

        def release(self):
            released.set()

    monkeypatch.setattr(frame_capture.cv2, "VideoCapture", FakeCapture)
    with FrameCapture(
        str(source), loop=False, retry=False, queue_size=2, report_status=lambda _: None
    ) as reader:
        assert released.wait(2)
        frames = [reader.read(timeout=1), reader.read(timeout=1)]
        assert [int(frame.image[0, 0, 0]) for frame in frames] == [4, 5]
        assert frames[-1].timestamp == pytest.approx(0.006)
        assert reader.dropped_frames == 4
        with pytest.raises(StopIteration):
            reader.read(timeout=1)


def test_removing_and_restoring_open_file_reports_health(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.touch()
    statuses = Queue()

    class FakeCapture:
        def open(self, _):
            return True

        def get(self, _):
            return 30.0

        def read(self):
            return True, np.zeros((2, 2, 3), dtype=np.uint8)

        def release(self):
            pass

    monkeypatch.setattr(frame_capture.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(frame_capture, "SOURCE_RETRY_SECONDS", 0.02)
    with FrameCapture(
        str(source), loop=True, retry=True, queue_size=1, report_status=statuses.put
    ) as reader:
        before = reader.read(timeout=2)
        source.unlink()
        assert statuses.get(timeout=2) == "source_disconnected"
        assert reader.connected is False
        source.touch()
        assert statuses.get(timeout=2) == "source_reconnected"
        after = reader.read(timeout=2)
        assert after.pass_id > before.pass_id
        assert after.timestamp > before.timestamp


def test_demo_zone_alert_debounces_reentry_and_rearms():
    zone = demo_zone("camera-1", [20, 20, 80, 80])
    engine = AnalyticsEngine()
    alerts = DemoRestrictedZoneAlerts()
    inside = Track(
        camera_id="camera-1", track_id=1, class_id=0, confidence=0.9, bbox=(40, 20, 50, 45)
    )
    outside = inside.model_copy(update={"bbox": (2, 2, 6, 6)})

    def process(track, seconds):
        analytics = engine.process([track], zones=[zone], timestamp=seconds)
        return alerts.evaluate(analytics.events, seconds)

    assert process(outside, 0) == []
    first = process(inside, 1)
    assert len(first) == 1
    assert first[0].payload.metadata == {"demo": True}
    assert process(inside, 2) == []
    assert process(outside, 2.25) == []
    assert process(inside, 2.5) == []
    assert process(outside, 3) == []
    assert len(process(inside, 4)) == 1
