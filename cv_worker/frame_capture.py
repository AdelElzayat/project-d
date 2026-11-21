from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic
from typing import Any, Self

import cv2
import numpy as np

SOURCE_RETRY_SECONDS = 2.0


def _seek_to_frame(capture: Any, position: int) -> bool:
    """Try to move a file capture to ``position``; report whether it worked.

    Live streams and backends without reliable seeking simply return False so
    the caller can fall back to decoding and discarding skipped frames.
    """

    setter = getattr(capture, "set", None)
    if not callable(setter):
        return False
    try:
        if not setter(cv2.CAP_PROP_POS_FRAMES, float(position)):
            return False
        getter = getattr(capture, "get", None)
        if callable(getter):
            actual = getter(cv2.CAP_PROP_POS_FRAMES)
            if not isfinite(actual) or abs(actual - position) > 1:
                return False
        return True
    except (cv2.error, OSError, TypeError, ValueError):
        return False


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
        frame_skip: int = 0,
    ) -> None:
        if queue_size < 1:
            raise ValueError("queue_size must be at least 1")
        if frame_skip < 0:
            raise ValueError("frame_skip must be 0 or greater")

        self._source = source
        self._file = Path(source) if isinstance(source, str) and "://" not in source else None
        self._loop = loop
        self._retry = retry
        self._frame_skip = frame_skip
        self._report_status = report_status
        self._frames: deque[CapturedFrame] = deque(maxlen=queue_size)
        self._condition = Condition()
        self._stop = Event()
        self._thread = Thread(target=self._run, name="frame-capture", daemon=True)
        self._finished = False
        self._error: Exception | None = None
        self.connected = False
        self.dropped_frames = 0

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        self._thread.join(timeout=3.0)

    def read(self, *, timeout: float) -> CapturedFrame | None:
        with self._condition:
            self._condition.wait_for(
                lambda: bool(self._frames) or self._finished, timeout=timeout
            )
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

    def _enqueue(self, frame: CapturedFrame) -> None:
        with self._condition:
            if len(self._frames) == self._frames.maxlen:
                self.dropped_frames += 1
            self._frames.append(frame)
            self._condition.notify()

    def _run(self) -> None:
        pass_id = 0
        timestamp = 0.0
        started = monotonic()
        try:
            while not self._stop.is_set():
                if self._file is not None and not self._file.is_file():
                    self._set_connected(False)
                    if not self._retry or self._stop.wait(SOURCE_RETRY_SECONDS):
                        break
                    continue

                capture = cv2.VideoCapture()
                opened = False
                read_frame = False
                interrupted = False
                try:
                    opened = capture.open(self._source)
                    if opened:
                        source_fps = capture.get(cv2.CAP_PROP_FPS)
                        if not isfinite(source_fps) or source_fps <= 0:
                            source_fps = 30.0
                        stride = self._frame_skip + 1
                        fps = source_fps / stride
                        frame_interval = stride / source_fps
                        seek_enabled = self._file is not None and self._frame_skip > 0
                        frame_index = 0
                        timestamp_offset = timestamp
                        next_read = monotonic()

                        while not self._stop.is_set():
                            if self._file is not None and not self._file.is_file():
                                interrupted = True
                                break

                            keep_frame = frame_index % stride == 0
                            if not keep_frame and seek_enabled:
                                target = frame_index + (stride - frame_index % stride)
                                if _seek_to_frame(capture, target):
                                    frame_index = target
                                    keep_frame = True
                                else:
                                    # Live sources never seek; file backends may
                                    # refuse. Decode-and-discard stays correct.
                                    seek_enabled = False

                            success, image = capture.read()
                            if not success:
                                interrupted = self._file is None
                                break

                            captured_at = monotonic()
                            read_frame = True
                            self._set_connected(True)
                            timestamp = (
                                timestamp_offset + (frame_index + 1) / source_fps
                                if self._file is not None
                                else captured_at - started
                            )
                            frame_index += 1
                            if keep_frame:
                                self._enqueue(
                                    CapturedFrame(image, fps, pass_id, timestamp, captured_at)
                                )
                            if self._file is not None:
                                next_read = max(next_read + frame_interval, captured_at)
                                self._stop.wait(max(0.0, next_read - monotonic()))
                except cv2.error:
                    interrupted = True
                finally:
                    capture.release()

                if self._stop.is_set():
                    break

                pass_id += 1
                normal_end = (
                    opened
                    and read_frame
                    and not interrupted
                    and (self._file is None or self._file.is_file())
                )
                if normal_end:
                    if self._loop and self._file is not None:
                        continue
                    break

                self._set_connected(False)
                if not self._retry or self._stop.wait(SOURCE_RETRY_SECONDS):
                    break
        except (cv2.error, OSError, RuntimeError, TypeError, ValueError) as error:
            self._error = error
        finally:
            with self._condition:
                self._finished = True
                self._condition.notify_all()
