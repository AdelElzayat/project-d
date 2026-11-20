from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from math import hypot, isfinite
from pathlib import Path
from statistics import median
from typing import Any

import cv2
import numpy as np
from shapely.geometry import MultiPoint, Point
from shapely.geometry.polygon import Polygon

from contracts.tracking import Track
from cvcore.tracking.trajectory import bbox_reference_point

_WINDOW_SIZE = 5
_MIN_OBSERVATIONS = 5
_STATIONARY_KPH = 0.5
_MAX_GAP_SECONDS = 1.0
_METERS_PER_SECOND_TO_KPH = 3.6


@dataclass(frozen=True)
class SpeedCalibration:
    calibration_id: str
    camera_id: str
    image_width: int
    image_height: int
    fps: float
    homography: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]
    reference_pixels: tuple[tuple[float, float], ...] = ()
    cut_if_behind: bool = False

    def to_ground(self, pixel: tuple[float, float]) -> tuple[float, float] | None:
        u, v = float(pixel[0]), float(pixel[1])
        matrix = np.asarray(self.homography, dtype=float)
        x, y, w = matrix @ np.array([u, v, 1.0], dtype=float)
        if not isfinite(w) or w <= 0.0:
            return None
        ground_x, ground_y = x / w, y / w
        if not (isfinite(ground_x) and isfinite(ground_y)):
            return None
        return ground_x, ground_y

    def is_behind(self, pixel: tuple[float, float]) -> bool:
        if self.to_ground(pixel) is None:
            return True
        if len(self.reference_pixels) < 3:
            return False
        hull = MultiPoint(self.reference_pixels).convex_hull
        if not isinstance(hull, Polygon) or hull.is_empty:
            return False
        return not hull.covers(Point(float(pixel[0]), float(pixel[1])))


@dataclass(frozen=True)
class SpeedEstimate:
    track_id: int
    camera_id: str
    frame: int
    pixel_speed_px_s: float
    real_speed_kph: float
    window_frames: int
    calibration_id: str

    @property
    def pixel_label(self) -> str:
        return f"est. pixel speed: {self.pixel_speed_px_s:.0f} px/s"

    @property
    def real_label(self) -> str:
        return f"est. real-world speed: {self.real_speed_kph:.1f} km/h"


@dataclass(frozen=True)
class _SpeedSample:
    timestamp: float
    pixel_speed_px_s: float | None
    real_speed_mps: float | None


class SpeedEstimator:
    def __init__(self, calibration: SpeedCalibration) -> None:
        self.calibration = calibration
        self._history: dict[tuple[str, int], deque[_SpeedSample]] = {}
        self._last_pixels: dict[tuple[str, int], tuple[float, float]] = {}
        self._last_grounds: dict[tuple[str, int], tuple[float, float]] = {}

    def update(
        self,
        tracks: Iterable[Track],
        *,
        timestamp: float,
        frame: int = 0,
    ) -> list[SpeedEstimate]:
        if not isfinite(timestamp) or timestamp < 0.0:
            raise ValueError("timestamp must be a finite non-negative number.")

        estimates: list[SpeedEstimate] = []
        active: set[tuple[str, int]] = set()
        for track in tracks:
            identity = (track.camera_id, int(track.track_id))
            active.add(identity)
            if self.calibration.camera_id and track.camera_id != self.calibration.camera_id:
                self._history.pop(identity, None)
                continue

            pixel = bbox_reference_point(track.bbox)
            if self.calibration.cut_if_behind and self.calibration.is_behind(pixel):
                self._history.pop(identity, None)
                self._last_pixels.pop(identity, None)
                self._last_grounds.pop(identity, None)
                continue
            ground = self.calibration.to_ground(pixel)
            if ground is None:
                self._history.pop(identity, None)
                self._last_pixels.pop(identity, None)
                self._last_grounds.pop(identity, None)
                continue

            history = self._history.setdefault(identity, deque(maxlen=_WINDOW_SIZE))
            previous = history[-1].timestamp if history else None
            if previous is not None and (
                timestamp <= previous or timestamp - previous > _MAX_GAP_SECONDS
            ):
                history.clear()

            pixel_speed: float | None = None
            real_speed: float | None = None
            if history:
                elapsed = timestamp - history[-1].timestamp
                last_pixel = self._last_pixels[identity]
                last_ground = self._last_grounds[identity]
                pixel_speed = hypot(pixel[0] - last_pixel[0], pixel[1] - last_pixel[1]) / elapsed
                real_speed = hypot(ground[0] - last_ground[0], ground[1] - last_ground[1]) / elapsed

            self._last_pixels[identity] = pixel
            self._last_grounds[identity] = ground
            history.append(_SpeedSample(timestamp, pixel_speed, real_speed))

            pixel_speeds = [
                sample.pixel_speed_px_s
                for sample in history
                if sample.pixel_speed_px_s is not None
            ]
            real_speeds = [
                sample.real_speed_mps
                for sample in history
                if sample.real_speed_mps is not None
            ]
            if len(pixel_speeds) < _MIN_OBSERVATIONS - 1 or len(real_speeds) < _MIN_OBSERVATIONS - 1:
                continue

            real_speed_kph = median(real_speeds) * _METERS_PER_SECOND_TO_KPH
            if not isfinite(real_speed_kph) or real_speed_kph < _STATIONARY_KPH:
                continue

            estimates.append(
                SpeedEstimate(
                    track_id=int(track.track_id),
                    camera_id=track.camera_id,
                    frame=int(frame),
                    pixel_speed_px_s=float(median(pixel_speeds)),
                    real_speed_kph=real_speed_kph,
                    window_frames=len(history),
                    calibration_id=self.calibration.calibration_id,
                )
            )

        for identity in [key for key in self._history if key not in active]:
            self._history.pop(identity, None)
            self._last_pixels.pop(identity, None)
            self._last_grounds.pop(identity, None)
        return estimates

    def reset(self) -> None:
        self._history.clear()
        self._last_pixels.clear()
        self._last_grounds.clear()


def estimate_homography(reference_points: Iterable[dict[str, Any]]) -> np.ndarray:
    points = list(reference_points)
    if len(points) < 4:
        raise ValueError("At least four reference points are required.")
    source = np.array(
        [[float(point["pixel"][0]), float(point["pixel"][1])] for point in points],
        dtype=np.float64,
    )
    target = np.array(
        [[float(point["world"][0]), float(point["world"][1])] for point in points],
        dtype=np.float64,
    )
    matrix, mask = cv2.findHomography(source, target, method=0)
    if matrix is None or mask is None or not np.all(np.isfinite(matrix)) or not mask.all():
        raise ValueError("Could not estimate a homography from the reference points.")
    return matrix


def load_calibration(path: str | Path) -> SpeedCalibration:
    source = Path(path)
    data: Any = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError("Calibration file must contain a JSON object.")

    points = data.get("reference_points", [])
    if not isinstance(points, list):
        raise TypeError("reference_points must be a list.")

    matrix = data.get("homography")
    if matrix is None:
        homography = estimate_homography(points)
    else:
        homography = np.asarray(matrix, dtype=float)
    if homography.shape != (3, 3) or not np.all(np.isfinite(homography)):
        raise ValueError("homography must be a finite 3x3 matrix.")

    reference_pixels = tuple(
        (float(point["pixel"][0]), float(point["pixel"][1])) for point in points
    )
    if reference_pixels:
        centre_u = sum(pixel[0] for pixel in reference_pixels) / len(reference_pixels)
        centre_v = sum(pixel[1] for pixel in reference_pixels) / len(reference_pixels)
        denominator = homography[2, 0] * centre_u + homography[2, 1] * centre_v + homography[2, 2]
        if denominator < 0.0:
            homography = -homography

    width = int(data["image_width"])
    height = int(data["image_height"])
    fps = float(data["fps"])
    if width < 1 or height < 1 or not isfinite(fps) or fps <= 0.0:
        raise ValueError("Calibration needs a positive image size and frame rate.")

    return SpeedCalibration(
        calibration_id=str(data["calibration_id"]),
        camera_id=str(data.get("camera_id", "")),
        image_width=width,
        image_height=height,
        fps=fps,
        homography=tuple(tuple(row) for row in homography.tolist()),
        reference_pixels=reference_pixels,
        cut_if_behind=bool(data.get("cut_if_behind", False)),
    )
