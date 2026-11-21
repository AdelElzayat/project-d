"""YOLO implementation of the Week 1 Detector interface."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from ultralytics import YOLO

from contracts.detection import Detection
from cvcore.detection.settings import DEFAULT_INFERENCE_SIZE


class YOLODetector:
    """Run object detection on one OpenCV BGR frame at a time."""

    def __init__(
        self,
        model: str | Path = "yolov8n.pt",
        *,
        confidence: float = 0.25,
        classes: Sequence[int] | None = None,
        device: str | int = "cpu",
        imgsz: int = DEFAULT_INFERENCE_SIZE,
    ) -> None:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1.")
        if isinstance(imgsz, bool) or not isinstance(imgsz, int) or imgsz < 1:
            raise ValueError("imgsz must be a positive integer.")

        selected_classes = None if classes is None else list(classes)

        if selected_classes is not None and any(
            not isinstance(class_id, int) or class_id < 0
            for class_id in selected_classes
        ):
            raise ValueError(
                "classes must contain nonnegative integer class IDs."
            )

        self._model = YOLO(str(model))

        if self._model.task != "detect":
            raise ValueError(
                "Choose YOLO weights for the object-detection task."
            )

        self._settings = {
            "conf": confidence,
            "classes": selected_classes,
            "device": device,
            "imgsz": imgsz,
            "rect": False,
            "iou": 0.7,
            "save": False,
            "show": False,
            "verbose": False,
        }

    @property
    def inference_size(self) -> int:
        """Image size passed to YOLO for every inference."""

        return self._settings["imgsz"]

    def detect(
        self,
        frame: np.ndarray,
        *,
        camera_id: str,
    ) -> list[Detection]:
        """Return detections in original-frame pixels."""

        if not isinstance(camera_id, str) or not camera_id:
            raise ValueError("camera_id must be a nonempty string.")

        if (
            not isinstance(frame, np.ndarray)
            or frame.dtype != np.uint8
            or frame.ndim != 3
            or frame.shape[2] != 3
            or frame.shape[0] == 0
            or frame.shape[1] == 0
        ):
            raise ValueError(
                "frame must be a nonempty uint8 BGR image (H x W x 3)."
            )

        result = self._model.predict(
            source=frame,
            **self._settings,
        )[0]

        if result.boxes is None:
            return []

        # Move all detection values from GPU to CPU once.
        boxes = result.boxes.cpu()

        detections = []
        height, width = frame.shape[:2]

        for coordinates, confidence, class_id in zip(
            boxes.xyxy.tolist(),
            boxes.conf.tolist(),
            boxes.cls.tolist(),
            strict=True,
        ):
            x1, y1, x2, y2 = coordinates

            # Keep the bounding box inside the original image.
            x1 = float(np.clip(x1, 0, width))
            x2 = float(np.clip(x2, 0, width))
            y1 = float(np.clip(y1, 0, height))
            y2 = float(np.clip(y2, 0, height))

            # Skip boxes with no visible area.
            if x2 <= x1 or y2 <= y1:
                continue

            detections.append(
                Detection(
                    camera_id=camera_id,
                    class_id=int(class_id),
                    confidence=float(confidence),
                    bbox=(x1, y1, x2, y2),
                )
            )

        return detections