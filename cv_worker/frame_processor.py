"""Frame preprocessing helpers that preserve full-frame analytics coordinates."""

from collections.abc import Iterable
from typing import TypeAlias

import numpy as np

from contracts.detection import Detection

CropRegion: TypeAlias = tuple[int, int, int, int]


def parse_crop(value: str | None) -> CropRegion | None:
    """Parse an ``x,y,width,height`` crop region from the CLI."""

    if value is None or not value.strip():
        return None

    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("--crop must be x,y,width,height.")

    try:
        x, y, width, height = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("--crop values must be integers.") from error

    if x < 0 or y < 0 or width <= 0 or height <= 0:
        raise ValueError("--crop requires nonnegative origin and positive size.")

    return x, y, width, height


def crop_frame(frame: np.ndarray, crop: CropRegion) -> np.ndarray:
    """Return the configured region of ``frame``."""

    x, y, width, height = crop
    frame_height, frame_width = frame.shape[:2]
    if x + width > frame_width or y + height > frame_height:
        raise ValueError(
            f"Crop {crop} exceeds frame size ({frame_width}, {frame_height})."
        )
    return frame[y:y + height, x:x + width]


def translate_detections(
    detections: Iterable[Detection],
    crop: CropRegion,
) -> list[Detection]:
    """Move crop-relative detector boxes back into original-frame pixels."""

    offset_x, offset_y, _, _ = crop
    return [
        detection.model_copy(
            update={
                "bbox": (
                    detection.bbox[0] + offset_x,
                    detection.bbox[1] + offset_y,
                    detection.bbox[2] + offset_x,
                    detection.bbox[3] + offset_y,
                )
            }
        )
        for detection in detections
    ]
