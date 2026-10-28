"""Read a video file frame by frame, optionally restarting at the end."""

from collections.abc import Iterator
from pathlib import Path
from typing import Self

import cv2
import numpy as np


class VideoFileReader(Iterator[np.ndarray]):
    """Use with a 'with' block to close the video after processing."""

    def __init__(
        self,
        source: str | Path | int,
        *,
        loop: bool = False,
    ) -> None:
        self.source: str | Path | int = source

        if isinstance(source, int):
            self.source = source
        else:
            text = str(source)

            if "://" not in text:
                path = Path(text)

                if not path.is_file():
                    raise FileNotFoundError(
                        f"Video not found: {path}"
                    )

                self.source = path

        self.loop = loop
        self.restarts = 0
        self._closed = False
        self._capture = self._open_capture()

    def _open_capture(self) -> cv2.VideoCapture:
        capture = cv2.VideoCapture(
            self.source
            if isinstance(self.source, int)
            else str(self.source)
        )

        if not capture.isOpened():
            capture.release()
            raise RuntimeError(
                f"OpenCV could not open video: {self.source}"
            )

        return capture

    def __iter__(self) -> Self:
        return self

    def __next__(self) -> np.ndarray:
        if self._closed:
            raise StopIteration

        success, frame = self._capture.read()

        if not success:
            if not self.loop:
                self.close()
                raise StopIteration

            # Reopen the video to start from its beginning.
            self._capture.release()

            try:
                self._capture = self._open_capture()
                success, frame = self._capture.read()

                if not success:
                    raise RuntimeError(
                        f"Video has no readable frames: {self.source}"
                    )

            except Exception:
                self.close()
                raise

            self.restarts += 1

        return frame

    def close(self) -> None:
        if not self._closed:
            self._capture.release()
            self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()