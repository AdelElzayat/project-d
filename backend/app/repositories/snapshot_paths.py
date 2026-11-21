from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.snapshot_path import SnapshotPath


def create_snapshot_path(db: Session, path_data: dict[str, Any]) -> SnapshotPath:
    snapshot = SnapshotPath(**path_data)
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def get_snapshot_path(db: Session, snapshot_id: str) -> SnapshotPath | None:
    return db.get(SnapshotPath, snapshot_id)


def list_snapshot_paths_for_events(
    db: Session, event_ids: list[str]
) -> dict[str, str]:
    if not event_ids:
        return {}
    rows = db.scalars(
        select(SnapshotPath)
        .where(SnapshotPath.event_id.in_(event_ids))
        .order_by(SnapshotPath.created_at.desc(), SnapshotPath.snapshot_id)
    ).all()
    return {
        row.event_id: row.path for row in rows if row.event_id is not None
    }
