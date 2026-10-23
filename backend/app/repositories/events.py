from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.event import Event


def list_events(db: Session, camera_id: str | None = None, limit: int = 100) -> list[Event]:
    query = select(Event)
    if camera_id:
        query = query.where(Event.camera_id == camera_id)
    return db.scalars(query.limit(limit)).all()


def get_event(db: Session, event_id: str) -> Event | None:
    return db.get(Event, event_id)


def create_event(db: Session, event_data: dict[str, Any]) -> Event:
    event = Event(**event_data)
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def create_retention_contig(db: Session, contig_data: dict[str, Any]) -> "RetentionContig":
    from app.db.models.retention_contig import RetentionContig

    contig = RetentionContig(**contig_data)
    db.add(contig)
    db.commit()
    db.refresh(contig)
    return contig
