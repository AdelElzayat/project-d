from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.event import Event
from app.db.models.snapshot_path import SnapshotPath
from app.db.session import get_engine
from contracts.zone_events import Event as ContractEvent

logger = logging.getLogger(__name__)


def _store_snapshot_path(
    db: Session, *, camera_id: str, event_id: str, snapshot_path: str
) -> None:
    """Attach a snapshot row without letting a bad FK destroy the event."""
    try:
        with db.begin_nested():
            db.add(
                SnapshotPath(
                    camera_id=camera_id,
                    event_id=event_id,
                    path=snapshot_path,
                )
            )
    except IntegrityError:
        # The outer transaction stays intact; the failed savepoint was rolled
        # back by SQLAlchemy when the context manager exited.
        logger.warning(
            "snapshot path for event %s was rejected (unknown camera %s)",
            event_id,
            camera_id,
        )


def persist_event(
    db: Session,
    contract_event: ContractEvent,
    snapshot_path: str | None = None,
) -> Event:
    payload = contract_event.payload
    event = db.get(Event, payload.event_id)
    if event is not None:
        # Retried messages can carry data the first copy did not have.
        changed = False
        if event.trajectory is None and payload.trajectory is not None:
            event.trajectory = [
                point.model_dump() for point in payload.trajectory
            ]
            changed = True
        if snapshot_path:
            existing = db.scalars(
                select(SnapshotPath).where(SnapshotPath.event_id == payload.event_id)
            ).all()
            if not any(row.path == snapshot_path for row in existing):
                _store_snapshot_path(
                    db,
                    camera_id=contract_event.camera_id,
                    event_id=payload.event_id,
                    snapshot_path=snapshot_path,
                )
                changed = True
        if changed:
            db.commit()
            db.refresh(event)
        return event
    trajectory = None
    if payload.trajectory is not None:
        trajectory = [point.model_dump() for point in payload.trajectory]
    event = Event(
        event_id=payload.event_id,
        camera_id=contract_event.camera_id,
        timestamp=contract_event.timestamp,
        event_type=payload.event_type.value,
        zone_id=payload.zone_id,
        rule_type=payload.rule_type.value if payload.rule_type else None,
        track_id=payload.track_id,
        class_id=payload.class_id,
        confidence=payload.confidence,
        bbox=list(payload.bbox) if payload.bbox is not None else None,
        point=payload.point.model_dump() if payload.point is not None else None,
        trajectory=trajectory,
        event_metadata=payload.metadata,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    if snapshot_path:
        _store_snapshot_path(
            db,
            camera_id=contract_event.camera_id,
            event_id=payload.event_id,
            snapshot_path=snapshot_path,
        )
    return event


def persist_message(message: dict[str, Any]) -> Event | None:
    if message.get("type") != "event":
        return None
    contract_event = ContractEvent.model_validate(message)
    metadata = contract_event.payload.metadata
    snapshot_path = metadata.get("snapshot_path") if isinstance(metadata, dict) else None
    if not isinstance(snapshot_path, str) or not snapshot_path:
        snapshot_path = None
    with Session(get_engine()) as db:
        return persist_event(db, contract_event, snapshot_path=snapshot_path)


def event_message(event: Event) -> dict[str, Any]:
    return {
        "type": "event",
        "camera_id": event.camera_id,
        "timestamp": event.timestamp.isoformat(),
        "payload": {
            "event_id": event.event_id,
            "event_type": event.event_type,
            "zone_id": event.zone_id,
            "rule_type": event.rule_type,
            "track_id": event.track_id,
            "class_id": event.class_id,
            "confidence": event.confidence,
            "bbox": event.bbox,
            "point": event.point,
            "trajectory": event.trajectory,
            "metadata": event.event_metadata or {},
        },
    }


def event_response(event: Event, snapshot_path: str | None = None) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "camera_id": event.camera_id,
        "timestamp": event.timestamp,
        "event_type": event.event_type,
        "zone_id": event.zone_id,
        "rule_type": event.rule_type,
        "track_id": event.track_id,
        "class_id": event.class_id,
        "confidence": event.confidence,
        "bbox": event.bbox,
        "point": event.point,
        "trajectory": event.trajectory,
        "event_metadata": event.event_metadata or {},
        "status": "processed",
        "snapshot_path": snapshot_path,
        "snapshot_url": (
            f"/events/{event.event_id}/snapshot" if snapshot_path else None
        ),
        "created_at": event.created_at,
    }
