"""Stateful per-session analytics over the tracks in each frame.

Movement uses the bottom-center of each bounding box in image coordinates:
rightward x is positive and downward y is positive. The first observation of
a track has unknown direction; movement below the configured pixel threshold
is stationary. Unique identity is assumed to be (camera_id, track_id), and
each identity retains the class from its first observation until reset.
"""

from collections import Counter
from collections.abc import Iterable
from math import atan2, degrees, floor, hypot, isfinite

from contracts.analytics import AnalyticsResult, MovementDirection, TrackMovement
from contracts.tracking import Track
from cvcore.tracking.trajectory import bbox_reference_point

_DIRECTIONS = (
    MovementDirection.RIGHT,
    MovementDirection.DOWN_RIGHT,
    MovementDirection.DOWN,
    MovementDirection.DOWN_LEFT,
    MovementDirection.LEFT,
    MovementDirection.UP_LEFT,
    MovementDirection.UP,
    MovementDirection.UP_RIGHT,
)


class AnalyticsEngine:
    """Compute current class counts, session unique counts, and track movement."""

    def __init__(self, min_movement_px: float = 2.0) -> None:
        if not isfinite(min_movement_px) or min_movement_px < 0:
            raise ValueError("min_movement_px must be a finite non-negative number.")
        self.min_movement_px = float(min_movement_px)
        self._last_points: dict[tuple[str, int], tuple[float, float]] = {}
        self._classes: dict[tuple[str, int], int] = {}

    def process(self, tracks: Iterable[Track]) -> AnalyticsResult:
        """Analyze one frame's tracks and return current and cumulative counts."""
        track_list = list(tracks)
        batch_ids: set[tuple[str, int]] = set()
        points: list[tuple[str, int, Track, tuple[float, float]]] = []

        for track in track_list:
            if track.class_id < 0:
                raise ValueError("Track class_id must be non-negative.")
            identity = (track.camera_id, track.track_id)
            if identity in batch_ids:
                raise ValueError(
                    "Each camera_id/track_id pair may appear only once per frame."
                )
            batch_ids.add(identity)

            previous_class = self._classes.get(identity)
            if previous_class is not None and previous_class != track.class_id:
                raise ValueError(
                    "A track's class_id cannot change during an analytics session."
                )

            point = bbox_reference_point(track.bbox)
            if not all(isfinite(coordinate) for coordinate in point):
                raise ValueError("Track bounding-box coordinates must be finite.")
            points.append((identity[0], identity[1], track, point))

        current_counts: Counter[int] = Counter()
        movements: list[TrackMovement] = []
        for camera_id, track_id, track, point in points:
            identity = (camera_id, track_id)
            current_counts[track.class_id] += 1

            previous_point = self._last_points.get(identity)
            if previous_point is None:
                direction = MovementDirection.UNKNOWN
            else:
                dx = point[0] - previous_point[0]
                dy = point[1] - previous_point[1]
                distance = hypot(dx, dy)
                if distance == 0 or distance < self.min_movement_px:
                    direction = MovementDirection.STATIONARY
                else:
                    sector = floor((degrees(atan2(dy, dx)) + 22.5) / 45) % 8
                    direction = _DIRECTIONS[sector]

            self._classes.setdefault(identity, track.class_id)
            self._last_points[identity] = point
            movements.append(
                TrackMovement(
                    track_id=track_id,
                    class_id=track.class_id,
                    camera_id=camera_id,
                    direction=direction,
                )
            )

        unique_counts: Counter[int] = Counter(self._classes.values())
        return AnalyticsResult(
            current_counts=dict(sorted(current_counts.items())),
            total_unique_counts=dict(sorted(unique_counts.items())),
            movements=sorted(movements, key=lambda item: (item.camera_id, item.track_id)),
        )

    def reset(self) -> None:
        """Start a new analytics session and clear movement and unique state."""
        self._last_points.clear()
        self._classes.clear()
