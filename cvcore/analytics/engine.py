"""Stateful per-session analytics over the tracks in each frame.

Movement uses the bottom-center of each bounding box in image coordinates:
rightward x is positive and downward y is positive. The first observation of
a track has unknown direction; movement below the configured pixel threshold
is stationary. Unique identity is assumed to be (camera_id, track_id), and
each identity retains the class from its first observation until reset.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timezone
from math import atan2, degrees, floor, hypot, isfinite
from time import monotonic
from uuid import uuid4

from contracts.analytics import (
    AnalyticsResult,
    MovementDirection,
    TrackMovement,
)
from contracts.tracking import Track
from contracts.zone_events import (
    Event,
    EventPayload,
    EventType,
    LineGeometry,
    Point,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)
from cvcore.tracking.trajectory import (
    TrajectoryHistory,
    bbox_reference_point,
    simplify_trajectory,
)

_DEFAULT_CROSSING_GRACE_SECONDS = 5.0
_TRAJECTORY_HISTORY_LENGTH = 50
_TRAJECTORY_TOLERANCE_PX = 2.0
_TRAJECTORY_MAX_POINTS = 12
_SUPPORTED_RULES = {
    RuleType.LINE_CROSSING,
    RuleType.ZONE_ENTRY,
    RuleType.ZONE_EXIT,
    RuleType.DWELL_TIME,
    RuleType.COUNT_THRESHOLD,
    RuleType.UNUSUAL_COUNT,
    RuleType.OCCUPANCY_THRESHOLD,
}
_COUNT_RULES = {
    RuleType.COUNT_THRESHOLD,
    RuleType.UNUSUAL_COUNT,
    RuleType.OCCUPANCY_THRESHOLD,
}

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
    """Compute frame analytics and configured line/zone events."""

    def __init__(self, min_movement_px: float = 2.0) -> None:
        if not isfinite(min_movement_px) or min_movement_px < 0:
            raise ValueError("min_movement_px must be a finite non-negative number.")
        self.min_movement_px = float(min_movement_px)
        self._last_points: dict[tuple[str, int], tuple[float, float]] = {}
        self._classes: dict[tuple[str, int], int] = {}
        self._zone_configs: dict[tuple[str, str], ZoneConfig] = {}
        self._line_sides: dict[tuple[str, str, int], int] = {}
        self._last_crossings: dict[tuple[str, str, int], float] = {}
        self._zone_membership: dict[tuple[str, str, int], bool] = {}
        self._dwell_started_at: dict[tuple[str, str, int], float] = {}
        self._dwell_threshold_reached: set[tuple[str, str, int]] = set()
        self._count_triggered: dict[tuple[str, str], float] = {}
        self._count_above: set[tuple[str, str]] = set()
        self._last_rule_timestamps: dict[str, float] = {}
        self._rule_timestamp_sources: dict[str, bool] = {}
        self._trajectories: dict[str, TrajectoryHistory] = {}

    def process(
        self,
        tracks: Iterable[Track],
        *,
        zones: Iterable[ZoneConfig] | None = None,
        timestamp: float | None = None,
    ) -> AnalyticsResult:
        """Analyze a frame and evaluate configured rules.

        ``timestamp`` is elapsed frame time in seconds and is used for grace
        windows and dwell durations. If omitted while zones are supplied,
        elapsed monotonic time is used. Event envelope timestamps are UTC
        emission times, not video-relative timestamps.
        """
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
            if not all(isfinite(coordinate) for coordinate in track.bbox) or not all(
                isfinite(coordinate) for coordinate in point
            ):
                raise ValueError("Track bounding-box coordinates must be finite.")
            points.append((identity[0], identity[1], track, point))

        configured_zones: list[ZoneConfig] | None = None
        rule_timestamp: float | None = None
        if zones is not None:
            configured_zones = sorted(
                zones, key=lambda zone: (zone.camera_id, zone.zone_id)
            )
            zone_ids: set[tuple[str, str]] = set()
            for zone in configured_zones:
                zone_key = (zone.camera_id, zone.zone_id)
                if zone_key in zone_ids:
                    raise ValueError(
                        "Each camera_id/zone_id pair may be configured only once."
                    )
                zone_ids.add(zone_key)
                if zone.enabled and zone.rule_type not in _SUPPORTED_RULES:
                    raise ValueError(
                        f"Analytics rule {zone.rule_type.value!r} is not supported."
                    )

            rule_timestamp = monotonic() if timestamp is None else float(timestamp)
            if not isfinite(rule_timestamp) or rule_timestamp < 0:
                raise ValueError("timestamp must be a finite non-negative number.")
            uses_frame_timestamp = timestamp is not None
            for camera_id in {zone.camera_id for zone in configured_zones}:
                previous_timestamp = self._last_rule_timestamps.get(camera_id)
                if previous_timestamp is not None and rule_timestamp < previous_timestamp:
                    raise ValueError(
                        "Analytics timestamps must not move backwards per camera."
                    )
                previous_source = self._rule_timestamp_sources.get(camera_id)
                if (
                    previous_source is not None
                    and previous_source != uses_frame_timestamp
                ):
                    raise ValueError(
                        "Do not mix frame timestamps and implicit monotonic time "
                        "within an analytics session."
                    )

            cameras_with_rules = {
                zone.camera_id for zone in configured_zones if zone.enabled
            }
            for camera_id, _, track, point in points:
                if camera_id not in cameras_with_rules:
                    continue
                if not isfinite(track.confidence) or not 0 <= track.confidence <= 1:
                    raise ValueError(
                        "Tracks used by zone analytics need confidence between 0 and 1."
                    )
                if any(coordinate < 0 for coordinate in track.bbox) or any(
                    coordinate < 0 for coordinate in point
                ):
                    raise ValueError(
                        "Tracks used by zone analytics need non-negative image coordinates."
                    )

            self._sync_zones(configured_zones)

        zone_counts: dict[str, dict[int, int]] = {}
        events: list[Event] = []
        if configured_zones is not None and rule_timestamp is not None:
            for zone in configured_zones:
                if not isinstance(zone.geometry, PolygonGeometry):
                    continue
                counts, inside_tracks = self._count_zone(zone, points)
                zone_counts[zone.zone_id] = dict(sorted(counts.items()))
                if zone.enabled and zone.rule_type in _COUNT_RULES:
                    events.extend(
                        self._evaluate_count(zone, inside_tracks, rule_timestamp, counts)
                    )

        current_counts: Counter[int] = Counter()
        movements: list[TrackMovement] = []
        for camera_id, track_id, track, point in sorted(
            points, key=lambda item: (item[0], item[1])
        ):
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

            if configured_zones is not None and rule_timestamp is not None:
                trajectory_history = self._trajectories.get(camera_id)
                if trajectory_history is None:
                    trajectory_history = TrajectoryHistory(
                        max_length=_TRAJECTORY_HISTORY_LENGTH
                    )
                    self._trajectories[camera_id] = trajectory_history
                trajectory_history.update(track_id, point)
                trajectory = simplify_trajectory(
                    trajectory_history.history(track_id),
                    tolerance=_TRAJECTORY_TOLERANCE_PX,
                    max_points=_TRAJECTORY_MAX_POINTS,
                )
                for zone in configured_zones:
                    if (
                        not zone.enabled
                        or zone.camera_id != camera_id
                        or zone.rule_type in _COUNT_RULES
                    ):
                        continue
                    events.extend(
                        self._evaluate_zone(
                            zone,
                            track,
                            point,
                            previous_point,
                            rule_timestamp,
                            trajectory,
                        )
                    )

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

        if configured_zones is not None and rule_timestamp is not None:
            active_cameras = {zone.camera_id for zone in configured_zones}
            for camera_id in active_cameras:
                self._last_rule_timestamps[camera_id] = rule_timestamp
                self._rule_timestamp_sources[camera_id] = timestamp is not None

        unique_counts: Counter[int] = Counter(self._classes.values())
        return AnalyticsResult(
            current_counts=dict(sorted(current_counts.items())),
            total_unique_counts=dict(sorted(unique_counts.items())),
            movements=sorted(movements, key=lambda item: (item.camera_id, item.track_id)),
            events=events,
            zone_counts=dict(sorted(zone_counts.items())),
        )

    def _count_zone(
        self,
        zone: ZoneConfig,
        points: list[tuple[str, int, Track, tuple[float, float]]],
    ) -> tuple[Counter[int], list[Track]]:
        counts: Counter[int] = Counter()
        inside_tracks: list[Track] = []
        if not isinstance(zone.geometry, PolygonGeometry):
            return counts, inside_tracks
        for camera_id, _, track, point in points:
            if camera_id == zone.camera_id and _point_in_polygon(
                point, zone.geometry.points
            ):
                counts[track.class_id] += 1
                inside_tracks.append(track)
        return counts, inside_tracks

    def _evaluate_count(
        self,
        zone: ZoneConfig,
        inside_tracks: list[Track],
        timestamp: float,
        counts: Counter[int],
    ) -> list[Event]:
        if zone.threshold is None:
            raise ValueError("Count rules require a threshold.")
        state_key = (zone.camera_id, zone.zone_id)
        count = len(inside_tracks)
        if count <= zone.threshold:
            self._count_above.discard(state_key)
            return []
        if state_key in self._count_above:
            return []
        cooldown_seconds = (
            0.0 if zone.cooldown_ms is None else zone.cooldown_ms / 1000.0
        )
        previous = self._count_triggered.get(state_key)
        if previous is not None and timestamp - previous < cooldown_seconds:
            return []
        self._count_above.add(state_key)
        self._count_triggered[state_key] = timestamp
        return [
            Event(
                camera_id=zone.camera_id,
                timestamp=datetime.now(timezone.utc),
                payload=EventPayload(
                    event_id=str(uuid4()),
                    event_type=EventType.COUNT_INCREMENT,
                    zone_id=zone.zone_id,
                    rule_type=zone.rule_type,
                    metadata={
                        "count": count,
                        "threshold": float(zone.threshold),
                        "class_counts": dict(sorted(counts.items())),
                    },
                ),
            )
        ]

    def _sync_zones(self, zones: list[ZoneConfig]) -> None:
        current = {(zone.camera_id, zone.zone_id): zone for zone in zones}
        changed = {
            key
            for key, config in self._zone_configs.items()
            if key not in current or current[key] != config
        }
        self._line_sides = {
            key: value for key, value in self._line_sides.items() if key[:2] not in changed
        }
        self._last_crossings = {
            key: value
            for key, value in self._last_crossings.items()
            if key[:2] not in changed
        }
        self._zone_membership = {
            key: value
            for key, value in self._zone_membership.items()
            if key[:2] not in changed
        }
        self._dwell_started_at = {
            key: value
            for key, value in self._dwell_started_at.items()
            if key[:2] not in changed
        }
        self._dwell_threshold_reached = {
            key for key in self._dwell_threshold_reached if key[:2] not in changed
        }
        self._count_triggered = {
            key: value
            for key, value in self._count_triggered.items()
            if key[:2] not in changed
        }
        self._count_above = {
            key for key in self._count_above if key[:2] not in changed
        }
        self._zone_configs = current

    def _evaluate_zone(
        self,
        zone: ZoneConfig,
        track: Track,
        point: tuple[float, float],
        previous_point: tuple[float, float] | None,
        timestamp: float,
        trajectory: list[tuple[float, float]],
    ) -> list[Event]:
        state_key = (track.camera_id, zone.zone_id, track.track_id)
        if zone.rule_type == RuleType.LINE_CROSSING:
            if not isinstance(zone.geometry, LineGeometry):
                raise ValueError("Line-crossing rules require line geometry.")
            return self._evaluate_line(
                zone, track, point, previous_point, timestamp, state_key, trajectory
            )

        if not isinstance(zone.geometry, PolygonGeometry):
            raise TypeError(f"Rule {zone.rule_type.value} requires polygon geometry.")
        inside = _point_in_polygon(point, zone.geometry.points)
        was_inside = self._zone_membership.get(state_key)
        self._zone_membership[state_key] = inside

        if zone.rule_type == RuleType.ZONE_ENTRY:
            if inside and was_inside is not True:
                return [
                    _make_event(
                        zone,
                        track,
                        point,
                        EventType.ENTERED_ZONE,
                        datetime.now(timezone.utc),
                        trajectory=trajectory,
                    )
                ]
            return []

        if zone.rule_type == RuleType.ZONE_EXIT:
            if not inside and was_inside is True:
                return [
                    _make_event(
                        zone,
                        track,
                        point,
                        EventType.EXITED_ZONE,
                        datetime.now(timezone.utc),
                        trajectory=trajectory,
                    )
                ]
            return []

        if zone.rule_type == RuleType.DWELL_TIME:
            if zone.threshold is None:
                raise ValueError("Dwell-time rules require a threshold.")
            if inside:
                started_at = self._dwell_started_at.setdefault(state_key, timestamp)
                threshold = float(zone.threshold)
                elapsed = timestamp - started_at
                if (
                    elapsed >= threshold
                    and state_key not in self._dwell_threshold_reached
                ):
                    self._dwell_threshold_reached.add(state_key)
                    return [
                        _make_event(
                            zone,
                            track,
                            point,
                            EventType.DWELL_STARTED,
                            datetime.now(timezone.utc),
                            trajectory=trajectory,
                            dwell_duration_seconds=elapsed,
                            threshold_seconds=threshold,
                        )
                    ]
                return []

            started_at = self._dwell_started_at.pop(state_key, None)
            threshold_reached = state_key in self._dwell_threshold_reached
            self._dwell_threshold_reached.discard(state_key)
            if started_at is not None and threshold_reached:
                return [
                    _make_event(
                        zone,
                        track,
                        point,
                        EventType.DWELL_ENDED,
                        datetime.now(timezone.utc),
                        trajectory=trajectory,
                        dwell_duration_seconds=timestamp - started_at,
                        threshold_seconds=float(zone.threshold),
                    )
                ]
        return []

    def _evaluate_line(
        self,
        zone: ZoneConfig,
        track: Track,
        point: tuple[float, float],
        previous_point: tuple[float, float] | None,
        timestamp: float,
        state_key: tuple[str, str, int],
        trajectory: list[tuple[float, float]],
    ) -> list[Event]:
        if not isinstance(zone.geometry, LineGeometry):
            raise TypeError("Line-crossing rules require line geometry.")
        start, end = zone.geometry.points
        side = _signed_side(start, end, point)
        previous_side = self._line_sides.get(state_key)
        self._line_sides[state_key] = side if side else previous_side or 0
        if (
            previous_point is None
            or previous_side in (None, 0)
            or side == 0
            or side == previous_side
            or not _segments_intersect(previous_point, point, start, end)
        ):
            return []

        direction = "in" if previous_side < side else "out"
        if zone.geometry.direction not in ("both", direction):
            return []

        grace_seconds = (
            _DEFAULT_CROSSING_GRACE_SECONDS
            if zone.cooldown_ms is None
            else zone.cooldown_ms / 1000.0
        )
        previous_crossing = self._last_crossings.get(state_key)
        if (
            previous_crossing is not None
            and timestamp - previous_crossing < grace_seconds
        ):
            return []

        self._last_crossings[state_key] = timestamp
        return [
            _make_event(
                zone,
                track,
                point,
                EventType.LINE_CROSSED,
                datetime.now(timezone.utc),
                trajectory=trajectory,
                direction=direction,
                grace_window_ms=round(grace_seconds * 1000),
            )
        ]

    def reset(self) -> None:
        """Start a new analytics session and clear movement and unique state."""
        self._last_points.clear()
        self._classes.clear()
        self._zone_configs.clear()
        self._line_sides.clear()
        self._last_crossings.clear()
        self._zone_membership.clear()
        self._dwell_started_at.clear()
        self._dwell_threshold_reached.clear()
        self._count_triggered.clear()
        self._count_above.clear()
        self._last_rule_timestamps.clear()
        self._rule_timestamp_sources.clear()
        self._trajectories.clear()


def _signed_side(
    start: tuple[float, float],
    end: tuple[float, float],
    point: tuple[float, float],
) -> int:
    cross_product = (end[0] - start[0]) * (point[1] - start[1]) - (
        end[1] - start[1]
    ) * (point[0] - start[0])
    return (cross_product > 0) - (cross_product < 0)


def _segments_intersect(
    first_start: tuple[float, float],
    first_end: tuple[float, float],
    second_start: tuple[float, float],
    second_end: tuple[float, float],
) -> bool:
    def on_segment(
        start: tuple[float, float],
        end: tuple[float, float],
        point: tuple[float, float],
    ) -> bool:
        return (
            min(start[0], end[0]) <= point[0] <= max(start[0], end[0])
            and min(start[1], end[1]) <= point[1] <= max(start[1], end[1])
        )

    orientations = (
        _signed_side(first_start, first_end, second_start),
        _signed_side(first_start, first_end, second_end),
        _signed_side(second_start, second_end, first_start),
        _signed_side(second_start, second_end, first_end),
    )
    if orientations[0] * orientations[1] < 0 and orientations[2] * orientations[3] < 0:
        return True
    return (
        (orientations[0] == 0 and on_segment(first_start, first_end, second_start))
        or (orientations[1] == 0 and on_segment(first_start, first_end, second_end))
        or (orientations[2] == 0 and on_segment(second_start, second_end, first_start))
        or (orientations[3] == 0 and on_segment(second_start, second_end, first_end))
    )


def _point_in_polygon(
    point: tuple[float, float],
    polygon: list[tuple[float, float]],
) -> bool:
    inside = False
    for index, start in enumerate(polygon):
        end = polygon[(index + 1) % len(polygon)]
        if _signed_side(start, end, point) == 0 and (
            min(start[0], end[0]) <= point[0] <= max(start[0], end[0])
            and min(start[1], end[1]) <= point[1] <= max(start[1], end[1])
        ):
            return True
        if (start[1] > point[1]) != (end[1] > point[1]):
            crossing_x = start[0] + (point[1] - start[1]) * (
                (end[0] - start[0]) / (end[1] - start[1])
            )
            if point[0] < crossing_x:
                inside = not inside
    return inside


def _make_event(
    zone: ZoneConfig,
    track: Track,
    point: tuple[float, float],
    event_type: EventType,
    timestamp: datetime,
    *,
    trajectory: list[tuple[float, float]],
    **metadata: float | str,
) -> Event:
    return Event(
        camera_id=track.camera_id,
        timestamp=timestamp,
        payload=EventPayload(
            event_id=str(uuid4()),
            event_type=event_type,
            zone_id=zone.zone_id,
            rule_type=zone.rule_type,
            track_id=track.track_id,
            class_id=track.class_id,
            confidence=track.confidence,
            bbox=track.bbox,
            point=Point(x=point[0], y=point[1]),
            trajectory=[Point(x=x, y=y) for x, y in trajectory],
            metadata=metadata,
        ),
    )
