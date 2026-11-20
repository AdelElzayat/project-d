from queue import Empty, Queue
from threading import Event

import numpy as np
import pytest

from cv_worker import frame_capture
from cv_worker.frame_capture import FrameCapture


class FiniteCapture:
    def __init__(self):
        self.frames = iter(range(6))
        self.released = Event()

    def open(self, _):
        return True

    def get(self, _):
        return 1000.0

    def read(self):
        index = next(self.frames, None)
        if index is None:
            return False, None
        return True, np.full((2, 2, 3), index, dtype=np.uint8)

    def release(self):
        self.released.set()


def test_bounded_queue_drops_oldest_frames(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.touch()
    capture = FiniteCapture()
    monkeypatch.setattr(frame_capture.cv2, "VideoCapture", lambda: capture)
    statuses = Queue()

    with FrameCapture(
        str(source),
        loop=False,
        retry=False,
        queue_size=2,
        report_status=statuses.put,
    ) as reader:
        assert capture.released.wait(2)
        frames = [reader.read(timeout=1), reader.read(timeout=1)]
        assert [int(frame.image[0, 0, 0]) for frame in frames] == [4, 5]
        assert reader.dropped_frames == 4
        with pytest.raises(StopIteration):
            reader.read(timeout=1)

    with pytest.raises(Empty):
        statuses.get_nowait()


def test_frame_skip_keeps_every_nth_frame(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.touch()
    capture = FiniteCapture()
    monkeypatch.setattr(frame_capture.cv2, "VideoCapture", lambda: capture)

    with FrameCapture(
        str(source),
        loop=False,
        retry=False,
        queue_size=2,
        report_status=lambda _: None,
        frame_skip=2,
    ) as reader:
        assert capture.released.wait(2)
        frames = [reader.read(timeout=1), reader.read(timeout=1)]
        assert [int(frame.image[0, 0, 0]) for frame in frames] == [0, 3]
        assert all(frame.fps == pytest.approx(1000 / 3) for frame in frames)
        assert reader.dropped_frames == 0
        with pytest.raises(StopIteration):
            reader.read(timeout=1)


class EndlessCapture:
    def open(self, _):
        return True

    def get(self, _):
        return 30.0

    def read(self):
        return True, np.zeros((2, 2, 3), dtype=np.uint8)

    def release(self):
        pass


def test_removing_file_reports_disconnect_and_restore_resumes(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.touch()
    monkeypatch.setattr(frame_capture.cv2, "VideoCapture", EndlessCapture)
    monkeypatch.setattr(frame_capture, "SOURCE_RETRY_SECONDS", 0.02)
    statuses = Queue()

    with FrameCapture(
        str(source),
        loop=True,
        retry=True,
        queue_size=1,
        report_status=statuses.put,
    ) as reader:
        before = reader.read(timeout=2)
        assert before is not None

        source.unlink()
        assert statuses.get(timeout=2) == "source_disconnected"
        assert reader.connected is False

        source.touch()
        after = reader.read(timeout=2)
        assert after is not None
        assert after.pass_id > before.pass_id
        assert after.timestamp > before.timestamp

    with pytest.raises(Empty):
        statuses.get_nowait()
