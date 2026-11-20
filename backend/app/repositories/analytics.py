from datetime import datetime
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


def alerts_per_day(
    db: Session,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
) -> list[dict[str, Any]]:
    # The ix_alerts_day expression index on date(triggered_at) supports this grouping;
    # the triggered_at range filters below keep the scan bounded.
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
