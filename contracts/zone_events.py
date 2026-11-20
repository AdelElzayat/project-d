"""Prototype contract for CV event payloads and zone configuration.

This is a draft for review before any commit. It defines the shared event types,
zone/rule configuration, geometry formats, and alert schema used between the
CV worker and the backend/websocket consumers.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from math import isfinite
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EventType(str, Enum):
    """Primary event categories emitted by the CV worker or rule engine."""

    TRACK_CREATED = "track_created"
    TRACK_UPDATED = "track_updated"
    TRACK_LOST = "track_lost"
    LINE_CROSSED = "line_crossed"
    ENTERED_ZONE = "entered_zone"
    EXITED_ZONE = "exited_zone"
    COUNT_INCREMENT = "count_increment"
    OCCUPANCY_CHANGED = "occupancy_changed"
    DWELL_STARTED = "dwell_started"
    DWELL_ENDED = "dwell_ended"
    STOPPED = "stopped"
    SPEED_LIMIT_EXCEEDED = "speed_limit_exceeded"


class RuleType(str, Enum):
    """Zone/line rules the worker evaluates against tracks."""

    LINE_CROSSING = "line_crossing"
    ZONE_ENTRY = "zone_entry"
    ZONE_EXIT = "zone_exit"
    IN_ZONE = "in_zone"
    COUNT_THRESHOLD = "count_threshold"
    UNUSUAL_COUNT = "unusual_count"
    OCCUPANCY_THRESHOLD = "occupancy_threshold"
    DWELL_TIME = "dwell_time"
    STOPPED_TIME = "stopped_time"
    SPEED_LIMIT = "speed_limit"


ALERT_RULE_TYPES = frozenset(
    {
        RuleType.ZONE_ENTRY,
        RuleType.ZONE_EXIT,
        RuleType.IN_ZONE,
        RuleType.DWELL_TIME,
        RuleType.COUNT_THRESHOLD,
        RuleType.UNUSUAL_COUNT,
        RuleType.OCCUPANCY_THRESHOLD,
        RuleType.SPEED_LIMIT,
    }
)


class AlertSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Point(BaseModel):
    """Two-dimensional coordinate in image pixels."""

    x: float
    y: float

    @model_validator(mode="after")
    def validate_finite(self) -> Point:
        if not (isfinite(self.x) and isfinite(self.y)):
            raise ValueError("Point coordinates must be finite.")
        if self.x < 0 or self.y < 0:
            raise ValueError("Point coordinates must be non-negative image pixels.")
        return self


class PolygonGeometry(BaseModel):
    """Closed polygon used to represent a zone."""

    type: Literal["polygon"] = "polygon"
    points: list[tuple[float, float]] = Field(
        min_length=3,
        description="Closed polygon points in image coordinates; first point is not required to repeat the last point.",
    )

    @model_validator(mode="after")
    def validate_polygon(self) -> PolygonGeometry:
        if any(not (isfinite(x) and isfinite(y)) for x, y in self.points):
            raise ValueError("Polygon points must be finite numbers.")
        if any(x < 0 or y < 0 for x, y in self.points):
            raise ValueError("Polygon coordinates must be non-negative image pixels.")
        if len(set(self.points)) < 3:
            raise ValueError("Polygon requires at least 3 distinct points.")
        twice_area = sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(
                self.points, (*self.points[1:], self.points[0])
            )
        )
        if twice_area == 0:
            raise ValueError("Polygon points must enclose a non-zero area.")
        return self


class LineGeometry(BaseModel):
    """Open line segment used for crossing logic."""

    type: Literal["line"] = "line"
    points: tuple[tuple[float, float], tuple[float, float]] = Field(
        min_length=2,
        max_length=2,
        description="Start and end coordinates for the crossing line.",
    )
    direction: Literal["in", "out", "both"] = "both"
    thickness_px: int = Field(default=4, ge=1)

    @model_validator(mode="after")
    def validate_line(self) -> LineGeometry:
        if any(not (isfinite(x) and isfinite(y)) for x, y in self.points):
            raise ValueError("Line endpoints must be finite numbers.")
        if any(x < 0 or y < 0 for x, y in self.points):
            raise ValueError("Line coordinates must be non-negative image pixels.")
        if self.points[0] == self.points[1]:
            raise ValueError("Line endpoints must be distinct.")
        return self


Geometry = PolygonGeometry | LineGeometry


class ZoneConfig(BaseModel):
    """Shared zone definition used by the worker when evaluating object rules."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(min_length=1)
    camera_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    geometry: Geometry
    rule_type: RuleType
    enabled: bool = True
    threshold: int | float | None = Field(
        default=None,
        ge=0,
        description="Object count for count/occupancy rules; seconds for time-based rules; speed for speed-limit rules.",
    )
    cooldown_ms: int | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_rule_geometry(self) -> ZoneConfig:
        if self.rule_type == RuleType.LINE_CROSSING:
            if not isinstance(self.geometry, LineGeometry):
                raise ValueError("Line-crossing rules require line geometry.")
        else:
            if not isinstance(self.geometry, PolygonGeometry):
                raise ValueError(f"Rule {self.rule_type.value} requires polygon geometry.")
        threshold_rules = {
            RuleType.COUNT_THRESHOLD,
            RuleType.UNUSUAL_COUNT,
            RuleType.OCCUPANCY_THRESHOLD,
            RuleType.DWELL_TIME,
            RuleType.STOPPED_TIME,
            RuleType.SPEED_LIMIT,
        }
        if self.rule_type in threshold_rules and self.threshold is None:
            raise ValueError(f"Rule {self.rule_type.value} requires a threshold.")
        if self.rule_type not in threshold_rules and self.threshold is not None:
            raise ValueError(f"Rule {self.rule_type.value} does not use a threshold.")
        return self


class EventPayload(BaseModel):
    """Event-specific data carried by the backend's generic message envelope."""

    event_id: str = Field(min_length=1)
    event_type: EventType
    zone_id: str | None = None
    rule_type: RuleType | None = None
    track_id: int | None = None
    class_id: int | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    bbox: tuple[float, float, float, float] | None = None
    point: Point | None = None
    trajectory: list[Point] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_bbox(self) -> EventPayload:
        if self.bbox is not None:
            x1, y1, x2, y2 = self.bbox
            if not all(isfinite(value) for value in self.bbox):
                raise ValueError("Bounding-box coordinates must be finite.")
            if not (0 <= x1 < x2 and 0 <= y1 < y2):
                raise ValueError("Bounding box requires 0 <= x1 < x2 and 0 <= y1 < y2.")
        return self


class AlertPayload(BaseModel):
    """Alert-specific data carried by the backend's generic message envelope."""

    alert_id: str = Field(min_length=1)
    zone_id: str | None = None
    event_id: str | None = None
    rule_type: RuleType
    event_type: EventType
    severity: AlertSeverity = AlertSeverity.WARNING
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    status: Literal["active", "acknowledged", "resolved"] = "active"
    triggered_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: datetime | None = None
    track_id: int | None = None
    class_id: int | None = Field(default=None, ge=0)
    value: float | int | None = Field(default=None, ge=0)
    threshold: float | int | None = Field(default=None, ge=0)
    source: Literal["cv_worker", "rule_engine", "api"] = "rule_engine"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_resolution(self) -> AlertPayload:
        if self.status == "resolved" and self.resolved_at is None:
            raise ValueError("Resolved alerts must include resolved_at.")
        if self.resolved_at is not None:
            triggered_offset = self.triggered_at.utcoffset()
            resolved_offset = self.resolved_at.utcoffset()
            if (triggered_offset is None) != (resolved_offset is None):
                raise ValueError("Alert timestamps must both include timezones or both omit them.")
            if self.resolved_at < self.triggered_at:
                raise ValueError("resolved_at cannot be earlier than triggered_at.")
        return self


class Event(BaseModel):
    """Event message matching the backend ServerMessage envelope."""

    type: Literal["event"] = "event"
    camera_id: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: EventPayload


class Alert(BaseModel):
    """Alert message matching the backend ServerMessage envelope."""

    type: Literal["alert"] = "alert"
    camera_id: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: AlertPayload


# Example drafts
EXAMPLE_POLYGON: dict[str, Any] = {
    "type": "polygon",
    "points": [[10, 10], [500, 10], [500, 400], [10, 400]],
}

EXAMPLE_LINE: dict[str, Any] = {
    "type": "line",
    "points": [[100, 100], [600, 100]],
    "direction": "both",
    "thickness_px": 4,
}

EXAMPLE_ZONE: dict[str, Any] = {
    "zone_id": "zone-entrance-east",
    "camera_id": "cam-01",
    "name": "Entrance East",
    "geometry": {**EXAMPLE_LINE, "direction": "in"},
    "rule_type": "line_crossing",
    "enabled": True,
    "cooldown_ms": 5000,
}

EXAMPLE_EVENT: dict[str, Any] = {
    "type": "event",
    "camera_id": "cam-01",
    "timestamp": "2026-10-10T20:00:00Z",
    "payload": {
        "event_id": "evt-0172",
        "event_type": "line_crossed",
        "zone_id": "zone-entrance-east",
        "rule_type": "line_crossing",
        "track_id": 42,
        "class_id": 0,
        "confidence": 0.93,
        "bbox": [10, 10, 50, 50],
    },
}

EXAMPLE_ALERT: dict[str, Any] = {
    "type": "alert",
    "camera_id": "cam-01",
    "timestamp": "2026-10-10T20:00:00Z",
    "payload": {
        "alert_id": "alert-001",
        "zone_id": "zone-entrance-east",
        "event_id": "evt-0172",
        "rule_type": "line_crossing",
        "event_type": "line_crossed",
        "severity": "warning",
        "title": "Person crossed the monitored entrance",
        "description": "A person track crossed the entrance line in the inbound direction.",
        "status": "active",
        "track_id": 42,
        "class_id": 0,
        "value": 1,
        "threshold": 1,
        "source": "rule_engine",
    },
}
