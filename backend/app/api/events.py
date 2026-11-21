import logging
import mimetypes
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.config import get_settings
from app.repositories import events as events_repo
from app.repositories.snapshot_paths import list_snapshot_paths_for_events
from app.services.event_broadcaster import manager
from app.services.events import event_message, event_response, persist_event
from contracts.zone_events import Event as ContractEvent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def ingest_event(event: ContractEvent, db: SessionDep, current_user: Admin):
    metadata = event.payload.metadata
    snapshot_path = metadata.get("snapshot_path") if isinstance(metadata, dict) else None
    if not isinstance(snapshot_path, str) or not snapshot_path:
        snapshot_path = None
    persisted = persist_event(db, event, snapshot_path=snapshot_path)
    await manager.broadcast(event_message(persisted))
    snapshots = list_snapshot_paths_for_events(db, [persisted.event_id])
    return event_response(persisted, snapshots.get(persisted.event_id))


@router.get("")
def list_events(
    db: SessionDep,
    current_user: AdminOrViewer,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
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
def get_event_stats(
    db: SessionDep, current_user: AdminOrViewer, camera_id: str | None = None
):
    return events_repo.event_stats(db, camera_id=camera_id)


@router.get("/trajectories/history")
def list_event_trajectory_history(
    db: SessionDep,
    current_user: AdminOrViewer,
    event_type: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    track_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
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
def get_event(event_id: str, db: SessionDep, current_user: AdminOrViewer):
    row = events_repo.get_event(db, event_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    snapshots = list_snapshot_paths_for_events(db, [row.event_id])
    return event_response(row, snapshots.get(row.event_id))


@router.get("/{event_id}/trajectory")
def get_event_trajectory(event_id: str, db: SessionDep, current_user: AdminOrViewer):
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


@router.get("/{event_id}/snapshot")
def get_event_snapshot(event_id: str, db: SessionDep, current_user: AdminOrViewer):
    """Serve a stored event snapshot from the configured snapshot root.

    Snapshot rows contain worker-generated paths. Only files that resolve inside
    SNAPSHOT_ROOT are served, which prevents path traversal from a crafted event.
    """
    root_value = get_settings().snapshot_root
    if not root_value:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Snapshot storage is not configured",
        )
    snapshots = list_snapshot_paths_for_events(db, [event_id])
    stored = snapshots.get(event_id)
    if not stored:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found")

    root = Path(root_value).resolve()
    stored_path = Path(stored)
    candidates = [stored_path] if stored_path.is_absolute() else [
        root / stored_path,
        Path.cwd() / stored_path,
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            logger.warning("Snapshot path outside snapshot root rejected: %s", stored)
            continue
        if resolved.is_file():
            media_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
            return FileResponse(resolved, media_type=media_type, filename=resolved.name)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found")
