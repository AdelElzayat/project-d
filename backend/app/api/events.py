from datetime import datetime

from fastapi import APIRouter, HTTPException, status

from app.api.auth import SessionDep
from app.repositories import events as events_repo
from app.repositories.snapshot_paths import list_snapshot_paths_for_events
from app.services.event_broadcaster import manager
from app.services.events import event_message, event_response, persist_event
from contracts.zone_events import Event as ContractEvent

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def ingest_event(event: ContractEvent, db: SessionDep):
    persisted = persist_event(db, event)
    await manager.broadcast(event_message(persisted))
    return event_response(persisted)


@router.get("")
def list_events(
    db: SessionDep,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
):
    rows = events_repo.list_events_filtered(
        db,
        event_type=event_type,
        camera_id=camera_id,
        zone_id=zone_id,
        track_id=track_id,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    snapshots = list_snapshot_paths_for_events(db, [row.event_id for row in rows])
    return [event_response(row, snapshots.get(row.event_id)) for row in rows]


@router.get("/stats")
def get_event_stats(db: SessionDep):
    return events_repo.event_stats(db)


@router.get("/trajectories/history")
def list_event_trajectory_history(
    db: SessionDep,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
):
    rows = events_repo.list_event_trajectories(
        db,
        event_type=event_type,
        camera_id=camera_id,
        zone_id=zone_id,
        track_id=track_id,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return [
        {
            "event_id": row.event_id,
            "camera_id": row.camera_id,
            "timestamp": row.timestamp,
            "event_type": row.event_type,
            "zone_id": row.zone_id,
            "track_id": row.track_id,
            "trajectory": row.trajectory or [],
        }
        for row in rows
    ]


@router.get("/{event_id}")
def get_event(event_id: str, db: SessionDep):
    row = events_repo.get_event(db, event_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return event_response(row)


@router.get("/{event_id}/trajectory")
def get_event_trajectory(event_id: str, db: SessionDep):
    row = events_repo.get_event(db, event_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return {
        "event_id": row.event_id,
        "camera_id": row.camera_id,
        "timestamp": row.timestamp,
        "track_id": row.track_id,
        "trajectory": row.trajectory or [],
    }
