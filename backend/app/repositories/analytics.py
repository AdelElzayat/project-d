from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.alert import Alert
from app.db.models.event import Event

_BUCKETS = {"minute", "hour", "day"}


def _bucket_start(timestamp: datetime, bucket: str) -> datetime:
    if bucket == "minute":
        return timestamp.replace(second=0, microsecond=0)
    if bucket == "hour":
        return timestamp.replace(minute=0, second=0, microsecond=0)
    return timestamp.replace(hour=0, minute=0, second=0, microsecond=0)


def _event_conditions(
    *,
    since: datetime | None,
    until: datetime | None,
    camera_id: str | None,
) -> list[Any]:
    conditions = []
    if since is not None:
        conditions.append(Event.timestamp >= since)
    if until is not None:
        conditions.append(Event.timestamp < until)
    if camera_id:
        conditions.append(Event.camera_id == camera_id)
    return conditions


def counts_over_time(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
    bucket: str = "hour",
) -> list[dict[str, Any]]:
    if bucket not in _BUCKETS:
        raise ValueError(f"Unsupported bucket: {bucket}")

    query = select(Event.timestamp).where(
        *_event_conditions(since=since, until=until, camera_id=camera_id)
    )
    counts: dict[datetime, int] = {}
    for (timestamp,) in db.execute(query.order_by(Event.timestamp)):
        key = _bucket_start(timestamp, bucket)
        counts[key] = counts.get(key, 0) + 1
    return [{"bucket_start": key, "count": count} for key, count in counts.items()]


def counts_per_class(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
) -> list[dict[str, Any]]:
    conditions = _event_conditions(since=since, until=until, camera_id=camera_id)
    query = (
        select(Event.class_id, func.count())
        .where(Event.class_id.is_not(None), *conditions)
        .group_by(Event.class_id)
        .order_by(Event.class_id)
    )
    return [{"class_id": class_id, "count": count} for class_id, count in db.execute(query)]


def counts_per_zone(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
) -> list[dict[str, Any]]:
    conditions = _event_conditions(since=since, until=until, camera_id=camera_id)
    query = (
        select(Event.zone_id, func.count())
        .where(Event.zone_id.is_not(None), *conditions)
        .group_by(Event.zone_id)
        .order_by(Event.zone_id)
    )
    return [{"zone_id": zone_id, "count": count} for zone_id, count in db.execute(query)]


def zone_entry_exit_analytics(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
) -> list[dict[str, Any]]:
    conditions = _event_conditions(since=since, until=until, camera_id=camera_id)
    query = (
        select(Event.zone_id, Event.event_type, func.count())
        .where(
            Event.zone_id.is_not(None),
            Event.event_type.in_(("entered_zone", "exited_zone")),
            *conditions,
        )
        .group_by(Event.zone_id, Event.event_type)
        .order_by(Event.zone_id, Event.event_type)
    )
    stats: dict[str, dict[str, int]] = {}
    for zone_id, event_type, count in db.execute(query):
        zone_stats = stats.setdefault(zone_id, {"entries": 0, "exits": 0})
        if event_type == "entered_zone":
            zone_stats["entries"] = count
        elif event_type == "exited_zone":
            zone_stats["exits"] = count
    return [
        {
            "zone_id": zone_id,
            "entries": values["entries"],
            "exits": values["exits"],
        }
        for zone_id, values in stats.items()
    ]


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def dwell_time_analytics(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
) -> list[dict[str, Any]]:
    conditions = _event_conditions(since=since, until=until, camera_id=camera_id)
    query = select(
        Event.zone_id, Event.event_type, Event.timestamp, Event.event_metadata
    ).where(
        Event.zone_id.is_not(None),
        Event.event_type.in_(("dwell_ended", "dwell_started")),
        *conditions,
    )
    reference = _naive_utc(until) if until is not None else datetime.now(timezone.utc).replace(tzinfo=None)
    stats: dict[str, dict[str, float | int]] = {}
    for zone_id, event_type, timestamp, metadata in db.execute(query):
        if event_type == "dwell_started":
            # Ongoing dwells have no end event; report their duration up to the
            # query bound so they are not invisible in analytics.
            if timestamp is None:
                continue
            value = max(0.0, (reference - _naive_utc(timestamp)).total_seconds())
        else:
            if not isinstance(metadata, dict):
                continue
            duration = metadata.get("dwell_duration_seconds")
            if not isinstance(duration, (int, float)):
                continue
            value = float(duration)
        zone_stats = stats.setdefault(
            zone_id,
            {"dwell_events": 0, "total_dwell_seconds": 0.0, "max_dwell_seconds": 0.0},
        )
        zone_stats["dwell_events"] = int(zone_stats["dwell_events"]) + 1
        zone_stats["total_dwell_seconds"] = float(zone_stats["total_dwell_seconds"]) + value
        zone_stats["max_dwell_seconds"] = max(float(zone_stats["max_dwell_seconds"]), value)

    results = []
    for zone_id, values in stats.items():
        dwell_events = int(values["dwell_events"])
        total_dwell_seconds = float(values["total_dwell_seconds"])
        average_dwell_seconds = (
            total_dwell_seconds / dwell_events if dwell_events else 0.0
        )
        results.append(
            {
                "zone_id": zone_id,
                "dwell_events": dwell_events,
                "total_dwell_seconds": total_dwell_seconds,
                "average_dwell_seconds": average_dwell_seconds,
                "max_dwell_seconds": float(values["max_dwell_seconds"]),
            }
        )
    return sorted(results, key=lambda item: item["zone_id"])


def alerts_per_day(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
) -> list[dict[str, Any]]:
    # The ix_alerts_day index on triggered_at supports the bounded range
    # filters below; date(triggered_at) itself is not immutable on timestamptz
    # and therefore cannot be used as a PostgreSQL expression index.
    day = func.date(Alert.triggered_at)
    conditions = []
    if since is not None:
        conditions.append(Alert.triggered_at >= since)
    if until is not None:
        conditions.append(Alert.triggered_at < until)
    if camera_id:
        conditions.append(Alert.camera_id == camera_id)
    if zone_id:
        conditions.append(Alert.zone_id == zone_id)
    query = select(day, func.count()).where(*conditions).group_by(day).order_by(day)
    return [{"day": str(day_value), "count": count} for day_value, count in db.execute(query)]
