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
