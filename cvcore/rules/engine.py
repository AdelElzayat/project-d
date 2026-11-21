from collections.abc import Iterable, Mapping
from math import isfinite
from uuid import uuid4

from shapely.geometry import Point, Polygon

from contracts.tracking import Track
from contracts.zone_events import (
    ALERT_RULE_TYPES,
    Alert,
    AlertPayload,
    AlertSeverity,
    EventType,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)
from cvcore.tracking.trajectory import bbox_reference_point

DEFAULT_REARM_SECONDS = 60.0

_RESTRICTED_ZONE_RULES = {RuleType.ZONE_ENTRY, RuleType.IN_ZONE}
_COUNT_RULES = {
    RuleType.COUNT_THRESHOLD,
    RuleType.UNUSUAL_COUNT,
    RuleType.OCCUPANCY_THRESHOLD,
}
_SUPPORTED_RULES = set(ALERT_RULE_TYPES)
SUPPORTED_ALERT_RULE_TYPES = frozenset(_SUPPORTED_RULES)

_DebounceKey = tuple[str, str, str, int | None]


class RuleEngine:
    def __init__(self, rearm_seconds: float = DEFAULT_REARM_SECONDS) -> None:
        self.rearm_seconds = _validated_number(rearm_seconds, "rearm_seconds")
        self._last_triggered: dict[_DebounceKey, float] = {}
        self._dwell_started_at: dict[tuple[str, str, str, int], float] = {}
        self._inside_zone: dict[_DebounceKey, bool] = {}

    def evaluate(
        self,
        tracks: Iterable[Track],
        rules: Iterable[ZoneConfig],
        *,
        timestamp: float,
        track_speeds: Mapping[tuple[str, int], float] | None = None,
    ) -> list[Alert]:
        now = _validated_number(timestamp, "timestamp")
        prepared = _prepare_tracks(tracks)
        speeds = dict(track_speeds or {})
        alerts: list[Alert] = []

        for rule in rules:
            if not rule.enabled or rule.rule_type not in _SUPPORTED_RULES:
                continue
            if not isinstance(rule.geometry, PolygonGeometry):
                continue

            rearm_seconds = (
                self.rearm_seconds
                if rule.cooldown_ms is None
                else _validated_number(rule.cooldown_ms / 1000.0, "cooldown_ms")
            )
            relevant = [
                (track, point)
                for track, point in prepared
                if track.camera_id == rule.camera_id
            ]
            polygon = Polygon(rule.geometry.points)
            inside = [
                (track, point)
                for track, point in relevant
                if polygon.covers(Point(point))
            ]

            if rule.rule_type in _RESTRICTED_ZONE_RULES:
                alerts.extend(
                    self._evaluate_restricted_zone(rule, inside, now, rearm_seconds)
                )
            elif rule.rule_type == RuleType.ZONE_EXIT:
                alerts.extend(
                    self._evaluate_zone_exit(
                        rule, relevant, inside, now, rearm_seconds
                    )
                )
            elif rule.rule_type == RuleType.DWELL_TIME:
                alerts.extend(
                    self._evaluate_dwell(
                        rule, relevant, inside, now, rearm_seconds
                    )
                )
            elif rule.rule_type in _COUNT_RULES:
                alerts.extend(
                    self._evaluate_count(rule, inside, now, rearm_seconds)
                )
            elif rule.rule_type == RuleType.SPEED_LIMIT:
                alerts.extend(
                    self._evaluate_speed_limit(
                        rule, inside, now, rearm_seconds, speeds
                    )
                )

        return alerts

    def reset(self) -> None:
        self._last_triggered.clear()
        self._dwell_started_at.clear()
        self._inside_zone.clear()

    def _evaluate_restricted_zone(
        self,
        rule: ZoneConfig,
        inside: list[tuple[Track, tuple[float, float]]],
        timestamp: float,
        rearm_seconds: float,
    ) -> list[Alert]:
        alerts: list[Alert] = []
        for track, _ in inside:
            key = _debounce_key(rule, track.track_id)
            if self._triggered(key, timestamp, rearm_seconds):
                alerts.append(
                    _make_alert(rule, track, EventType.ENTERED_ZONE, 1, 1)
                )
        return alerts

    def _evaluate_zone_exit(
        self,
        rule: ZoneConfig,
        relevant: list[tuple[Track, tuple[float, float]]],
        inside: list[tuple[Track, tuple[float, float]]],
        timestamp: float,
        rearm_seconds: float,
    ) -> list[Alert]:
        inside_ids = {track.track_id for track, _ in inside}
        relevant_ids = {track.track_id for track, _ in relevant}
        alerts: list[Alert] = []

        for track, _ in relevant:
            key = _debounce_key(rule, track.track_id)
            was_inside = self._inside_zone.get(key)
            is_inside = track.track_id in inside_ids
            self._inside_zone[key] = is_inside
            if was_inside is True and not is_inside and self._triggered(
                key, timestamp, rearm_seconds
            ):
                alerts.append(
                    _make_alert(rule, track, EventType.EXITED_ZONE, 1, 1)
                )

        rule_prefix = _debounce_key(rule, None)[:-1]
        for key in list(self._inside_zone):
            if key[:-1] == rule_prefix and key[-1] not in relevant_ids:
                self._inside_zone.pop(key, None)

        return alerts

    def _evaluate_dwell(
        self,
        rule: ZoneConfig,
        relevant: list[tuple[Track, tuple[float, float]]],
        inside: list[tuple[Track, tuple[float, float]]],
        timestamp: float,
        rearm_seconds: float,
    ) -> list[Alert]:
        threshold = _validated_number(rule.threshold, "threshold")
        inside_ids = {track.track_id for track, _ in inside}
        alerts: list[Alert] = []

        for track, _ in relevant:
            state_key = (
                rule.rule_type.value,
                rule.zone_id,
                rule.camera_id,
                track.track_id,
            )
            if track.track_id not in inside_ids:
                self._dwell_started_at.pop(state_key, None)
                continue
            started_at = self._dwell_started_at.setdefault(state_key, timestamp)
            elapsed = timestamp - started_at
            if elapsed >= threshold and self._triggered(
                _debounce_key(rule, track.track_id), timestamp, rearm_seconds
            ):
                alerts.append(
                    _make_alert(
                        rule,
                        track,
                        EventType.DWELL_STARTED,
                        elapsed,
                        threshold,
                    )
                )

        return alerts

    def _evaluate_count(
        self,
        rule: ZoneConfig,
        inside: list[tuple[Track, tuple[float, float]]],
        timestamp: float,
        rearm_seconds: float,
    ) -> list[Alert]:
        threshold = _validated_number(rule.threshold, "threshold")
        count = len(inside)
        if count <= threshold:
            return []
        if not self._triggered(_debounce_key(rule, None), timestamp, rearm_seconds):
            return []
        return [
            _make_alert(
                rule,
                None,
                EventType.COUNT_INCREMENT,
                count,
                threshold,
            )
        ]

    def _evaluate_speed_limit(
        self,
        rule: ZoneConfig,
        inside: list[tuple[Track, tuple[float, float]]],
        timestamp: float,
        rearm_seconds: float,
        speeds: Mapping[tuple[str, int], float],
    ) -> list[Alert]:
        threshold = _validated_number(rule.threshold, "threshold")
        alerts: list[Alert] = []
        for track, _ in inside:
            speed = speeds.get((track.camera_id, track.track_id))
            if speed is None or not isfinite(speed) or speed <= threshold:
                continue
            if not self._triggered(
                _debounce_key(rule, track.track_id), timestamp, rearm_seconds
            ):
                continue
            alerts.append(
                _make_alert(
                    rule,
                    track,
                    EventType.SPEED_LIMIT_EXCEEDED,
                    float(speed),
                    threshold,
                )
            )
        return alerts

    def _triggered(
        self,
        key: _DebounceKey,
        timestamp: float,
        rearm_seconds: float,
    ) -> bool:
        previous = self._last_triggered.get(key)
        if previous is not None and timestamp - previous < rearm_seconds:
            return False
        self._last_triggered[key] = timestamp
        return True


def _validated_number(value: float, name: str) -> float:
    if not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative number.")
    return float(value)


def _prepare_tracks(tracks: Iterable[Track]) -> list[tuple[Track, tuple[float, float]]]:
    prepared: list[tuple[Track, tuple[float, float]]] = []
    identities: set[tuple[str, int]] = set()
    for track in tracks:
        identity = (track.camera_id, track.track_id)
        if identity in identities:
            raise ValueError(
                "Each camera_id/track_id pair may appear only once per frame."
            )
        identities.add(identity)
        if not all(isfinite(value) for value in track.bbox):
            raise ValueError("Track bounding-box coordinates must be finite.")
        prepared.append((track, bbox_reference_point(track.bbox)))
    return prepared


def _debounce_key(rule: ZoneConfig, track_id: int | None) -> _DebounceKey:
    return (rule.rule_type.value, rule.zone_id, rule.camera_id, track_id)


def _make_alert(
    rule: ZoneConfig,
    track: Track | None,
    event_type: EventType,
    value: float,
    threshold: float,
) -> Alert:
    title, description = _alert_text(rule, track, event_type, value, threshold)
    severity = _alert_severity(rule)
    return Alert(
        camera_id=rule.camera_id,
        payload=AlertPayload(
            alert_id=str(uuid4()),
            zone_id=rule.zone_id,
            rule_type=rule.rule_type,
            event_type=event_type,
            severity=severity,
            title=title,
            description=description,
            track_id=track.track_id if track is not None else None,
            class_id=track.class_id if track is not None else None,
            value=value,
            threshold=threshold,
            source="rule_engine",
        ),
    )


def _alert_text(
    rule: ZoneConfig,
    track: Track | None,
    event_type: EventType,
    value: float,
    threshold: float,
) -> tuple[str, str]:
    if event_type == EventType.ENTERED_ZONE:
        title = f"Restricted zone activity: {rule.name}"
        description = (
            f"Track {track.track_id} is inside restricted zone "
            f"{rule.name} on camera {rule.camera_id}."
        )
        return title, description
    if event_type == EventType.DWELL_STARTED:
        title = f"Dwell time exceeded: {rule.name}"
        description = (
            f"Track {track.track_id} stayed in zone {rule.name} on camera "
            f"{rule.camera_id} for {value:.1f} seconds "
            f"(threshold {threshold:.1f})."
        )
        return title, description
    if event_type == EventType.EXITED_ZONE:
        title = f"Restricted zone exit: {rule.name}"
        description = (
            f"Track {track.track_id} left restricted zone "
            f"{rule.name} on camera {rule.camera_id}."
        )
        return title, description
    if event_type == EventType.SPEED_LIMIT_EXCEEDED:
        title = f"Speed limit exceeded: {rule.name}"
        track_id = track.track_id if track is not None else "unknown"
        description = (
            f"Track {track_id} was estimated at {value:.1f} km/h in zone {rule.name} "
            f"on camera {rule.camera_id} (threshold {threshold:.1f} km/h)."
        )
        return title, description
    title = f"Count threshold exceeded: {rule.name}"
    description = (
        f"{value} objects are inside zone {rule.name} on camera "
        f"{rule.camera_id} (threshold {threshold:.1f})."
    )
    return title, description


def _alert_severity(rule: ZoneConfig) -> AlertSeverity:
    configured = rule.metadata.get("severity", AlertSeverity.WARNING.value)
    try:
        return AlertSeverity(configured)
    except (TypeError, ValueError):
        return AlertSeverity.WARNING


_DEFAULT_ENGINE = RuleEngine()


def evaluate_rules(
    tracks: Iterable[Track],
    rules: Iterable[ZoneConfig],
    *,
    timestamp: float,
    track_speeds: Mapping[tuple[str, int], float] | None = None,
) -> list[Alert]:
    return _DEFAULT_ENGINE.evaluate(
        tracks, rules, timestamp=timestamp, track_speeds=track_speeds
    )


def reset_rules() -> None:
    _DEFAULT_ENGINE.reset()
