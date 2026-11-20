"""Read video independently of inference and keep a bounded queue of recent frames."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic

import cv2
import numpy as np

SOURCE_RETRY_SECONDS = 2.0


@dataclass(frozen=True)
class CapturedFrame:
    image: np.ndarray
    fps: float
    pass_id: int
    timestamp: float
    captured_at: float


class FrameCapture:
    def __init__(
        self,
        source: str | int,
        *,
        loop: bool,
        retry: bool,
        queue_size: int,
        report_status: Callable[[str], None],
    ) -> None:
        if queue_size < 1:
            raise ValueError("queue_size must be at least 1")
        self._source = source
        self._file = Path(source) if isinstance(source, str) and "://" not in source else None
        self._loop = loop
        self._retry = retry
        self._report_status = report_status
        self._frames: deque[CapturedFrame] = deque(maxlen=queue_size)
        self._condition = Condition()
        self._stop = Event()
        self._thread = Thread(target=self._run, name="frame-capture", daemon=True)
        self._finished = False
        self._error: Exception | None = None
        self.connected: bool | None = None
        self.dropped_frames = 0

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join(timeout=3.0)

    def read(self, *, timeout: float) -> CapturedFrame | None:
        """Return the oldest retained frame, or None when the queue is idle."""
        with self._condition:
            self._condition.wait_for(lambda: self._frames or self._finished, timeout=timeout)
            if self._frames:
                return self._frames.popleft()
            if self._error is not None:
                raise self._error
            if self._finished:
                raise StopIteration
            return None

    def _set_connected(self, connected: bool) -> None:
        with self._condition:
            previous = self.connected
            if previous == connected:
                return
            self.connected = connected
            if not connected:
                self.dropped_frames += len(self._frames)
                self._frames.clear()
        if not connected:
            self._report_status("source_disconnected")
        elif previous is False:
            self._report_status("source_reconnected")

    def _run(self) -> None:
        pass_id = 0
        timestamp = 0.0
        started = monotonic()
        try:
            while not self._stop.is_set():
                capture = cv2.VideoCapture()
                read_frame = False
                interrupted = False
                try:
                    if (self._file is None or self._file.is_file()) and capture.open(self._source):
                        fps = capture.get(cv2.CAP_PROP_FPS)
                        if not isfinite(fps) or fps <= 0:
                            fps = 30.0
                        next_read = monotonic()
                        while not self._stop.is_set():
                            if self._file is not None and not self._file.is_file():
                                interrupted = True
                                break
                            success, image = capture.read()
                            if not success:
                                break
                            captured_at = monotonic()
                            read_frame = True
                            self._set_connected(True)
                            timestamp = (
                                timestamp + 1 / fps
                                if self._file is not None
                                else captured_at - started
                            )
                            frame = CapturedFrame(image, fps, pass_id, timestamp, captured_at)
                            with self._condition:
                                if len(self._frames) == self._frames.maxlen:
                                    self.dropped_frames += 1
                                self._frames.append(frame)
                                self._condition.notify()
                            if self._file is not None:
                                next_read = max(next_read + 1 / fps, captured_at)
                                self._stop.wait(max(0.0, next_read - monotonic()))
                except cv2.error:
                    interrupted = True
                finally:
                    capture.release()

                if self._stop.is_set():
                    break
                pass_id += 1
                if self._file is not None and read_frame and not interrupted and self._file.is_file():
                    if self._loop:
                        continue
                    break  # Normal end of a one-shot file.
                self._set_connected(False)
                if not self._retry or self._stop.wait(SOURCE_RETRY_SECONDS):
                    break
        except Exception as error:  # noqa: BLE001 - Propagate to the consumer thread.
            self._error = error
        finally:
            with self._condition:
                self._finished = True
                self._condition.notify_all()
