"""Week 1 Detector interface draft, pending team review."""

from typing import Protocol

import numpy as np

from contracts.detection import Detection


class Detector(Protocol):
    def detect(
        self, frame: np.ndarray, *, camera_id: str
    ) -> list[Detection]:
        """Detect objects in one OpenCV BGR frame (uint8, H x W x 3).

        Each result must carry the supplied camera_id and use bounding boxes
        in original-frame pixels. Return an empty list if nothing is detected.
        """
        ...