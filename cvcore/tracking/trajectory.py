from collections import deque
from collections.abc import Iterable
from math import isfinite

from shapely.geometry import LineString, Point

from contracts.tracking import Track


def bbox_reference_point(
    bbox: tuple[float, float, float, float], mode: str = "bottom_center"
) -> tuple[float, float]:
    x1 = float(bbox[0])
    y1 = float(bbox[1])
    x2 = float(bbox[2])
    y2 = float(bbox[3])
    if not (x2 > x1 and y2 > y1):
        raise ValueError("bbox requires x1 < x2 and y1 < y2.")
    cx = (x1 + x2) / 2.0
    if mode == "bottom_center":
        return (cx, float(y2))
    if mode in ("centroid", "center"):
        return (cx, (float(y1) + float(y2)) / 2.0)
    raise ValueError("mode must be 'bottom_center' or 'centroid'.")


def euclidean_distance(
    first: tuple[float, float], second: tuple[float, float]
) -> float:
    return float(
        Point(float(first[0]), float(first[1])).distance(
            Point(float(second[0]), float(second[1]))
        )
    )


def path_length(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    coords = [(float(x), float(y)) for x, y in points]
    return float(LineString(coords).length)


def displacement(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    start = points[0]
    end = points[-1]
    return euclidean_distance(
        (float(start[0]), float(start[1])), (float(end[0]), float(end[1]))
    )


def simplify_trajectory(
    points: Iterable[tuple[float, float]],
    *,
    tolerance: float = 2.0,
    max_points: int = 12,
) -> list[tuple[float, float]]:
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite non-negative number.")
    if not isinstance(max_points, int) or max_points < 2:
        raise ValueError("max_points must be an integer of at least 2.")

    coords: list[tuple[float, float]] = []
    for x, y in points:
        point = (float(x), float(y))
        if not coords or point != coords[-1]:
            coords.append(point)
    if len(coords) < 3:
        return coords

    simplified = _simplify_segment(coords, float(tolerance))
    if len(simplified) <= max_points:
        return simplified

    last_index = len(simplified) - 1
    step = last_index / (max_points - 1)
    indices = sorted({round(index * step) for index in range(max_points)})
    return [simplified[index] for index in indices]


def _simplify_segment(
    points: list[tuple[float, float]], tolerance: float
) -> list[tuple[float, float]]:
    if len(points) <= 2:
        return list(points)

    first, last = points[0], points[-1]
    dx, dy = last[0] - first[0], last[1] - first[1]
    length_squared = dx * dx + dy * dy
    threshold_squared = tolerance * tolerance
    farthest_index = -1
    farthest_distance = threshold_squared

    for index in range(1, len(points) - 1):
        x, y = points[index]
        if length_squared == 0:
            distance_squared = (x - first[0]) ** 2 + (y - first[1]) ** 2
        else:
            projection = ((x - first[0]) * dx + (y - first[1]) * dy) / length_squared
            projection = min(1.0, max(0.0, projection))
            nearest_x = first[0] + projection * dx
            nearest_y = first[1] + projection * dy
            distance_squared = (x - nearest_x) ** 2 + (y - nearest_y) ** 2
        if distance_squared > farthest_distance:
            farthest_distance = distance_squared
            farthest_index = index

    if farthest_index < 0:
        return [first, last]
    return _simplify_segment(points[: farthest_index + 1], tolerance)[:-1] + (
        _simplify_segment(points[farthest_index:], tolerance)
    )


class TrajectoryHistory:
    def __init__(self, max_length: int = 30) -> None:
        if not isinstance(max_length, int) or max_length < 1:
            raise ValueError("max_length must be a positive integer.")
        self.max_length = int(max_length)
        self._tracks: dict[int, deque[tuple[float, float]]] = {}

    def update(self, track_id: int, point: tuple[float, float]) -> None:
        key = int(track_id)
        value = (float(point[0]), float(point[1]))
        history = self._tracks.get(key)
        if history is None:
            history = deque(maxlen=self.max_length)
            self._tracks[key] = history
        history.append(value)

    def add_tracks(self, tracks: Iterable[Track], mode: str = "bottom_center") -> None:
        for track in tracks:
            self.update(int(track.track_id), bbox_reference_point(track.bbox, mode))

    def history(self, track_id: int) -> list[tuple[float, float]]:
        history = self._tracks.get(int(track_id))
        if history is None:
            return []
        return list(history)

    def last(self, track_id: int) -> tuple[float, float] | None:
        history = self._tracks.get(int(track_id))
        if not history:
            return None
        return history[-1]

    def path_length(self, track_id: int) -> float:
        return path_length(self.history(track_id))

    def displacement(self, track_id: int) -> float:
        return displacement(self.history(track_id))

    def track_ids(self) -> list[int]:
        return sorted(self._tracks.keys())

    def prune(self, active_ids: Iterable[int]) -> None:
        active = {int(track_id) for track_id in active_ids}
        for track_id in [key for key in self._tracks if key not in active]:
            del self._tracks[track_id]

    def reset(self) -> None:
        self._tracks.clear()
