from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.event import Event


def _apply_event_filters(
    query,
    *,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
):
    if event_type:
        query = query.where(Event.event_type == event_type)
    if camera_id:
        query = query.where(Event.camera_id == camera_id)
    if zone_id:
        query = query.where(Event.zone_id == zone_id)
    if track_id is not None:
        query = query.where(Event.track_id == track_id)
    if since is not None:
        query = query.where(Event.timestamp >= since)
    if until is not None:
        query = query.where(Event.timestamp < until)
    return query


def list_events(db: Session, camera_id: str | None = None, limit: int = 100) -> list[Event]:
    query = select(Event)
    if camera_id:
        query = query.where(Event.camera_id == camera_id)
    return db.scalars(query.limit(limit)).all()


def list_events_filtered(
    db: Session,
    *,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Event]:
    query = _apply_event_filters(
        select(Event),
        event_type=event_type,
        camera_id=camera_id,
        zone_id=zone_id,
        track_id=track_id,
        since=since,
        until=until,
    )
    query = query.order_by(Event.timestamp.desc()).offset(offset).limit(limit)
    return db.scalars(query).all()


def list_event_trajectories(
    db: Session,
    *,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Event]:
    query = _apply_event_filters(
        select(Event).where(Event.trajectory.is_not(None)),
        event_type=event_type,
        camera_id=camera_id,
        zone_id=zone_id,
        track_id=track_id,
        since=since,
        until=until,
    )
    query = query.order_by(Event.timestamp.desc()).offset(offset).limit(limit)
    return db.scalars(query).all()


def event_stats(db: Session, camera_id: str | None = None) -> dict[str, Any]:
    query = select(Event.event_type, Event.camera_id)
    if camera_id:
        query = query.where(Event.camera_id == camera_id)
    subquery = query.subquery()
    total = db.scalar(select(func.count()).select_from(subquery)) or 0
    by_type = {
        event_type: count
        for event_type, count in db.execute(
            select(subquery.c.event_type, func.count())
            .select_from(subquery)
            .group_by(subquery.c.event_type)
        ).all()
    }
    by_camera = {
        event_camera_id: count
        for event_camera_id, count in db.execute(
            select(subquery.c.camera_id, func.count())
            .select_from(subquery)
            .group_by(subquery.c.camera_id)
        ).all()
    }
    return {"total": total, "by_type": by_type, "by_camera": by_camera}


def get_event(db: Session, event_id: str) -> Event | None:
    return db.get(Event, event_id)


def create_event(db: Session, event_data: dict[str, Any]) -> Event:
    event = Event(**event_data)
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def create_retention_contig(db: Session, contig_data: dict[str, Any]):
    from app.db.models.retention_contig import RetentionContig

    contig = RetentionContig(**contig_data)
    db.add(contig)
    db.commit()
    db.refresh(contig)
    return contig
