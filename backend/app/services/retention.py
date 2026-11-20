import argparse
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models.event import Event
from app.db.models.retention_config import RetentionConfig
from app.db.models.snapshot_path import SnapshotPath
from app.db.session import get_engine

logger = logging.getLogger(__name__)


def _expired_event_ids(
    db: Session, cutoff_by_type: dict[str, datetime], default_cutoff: datetime
) -> list[str]:
    query = select(Event.event_id).where(Event.timestamp < default_cutoff)
    if cutoff_by_type:
        query = query.where(Event.event_type.not_in(list(cutoff_by_type)))
    event_ids = list(db.scalars(query))
    for event_type, cutoff in cutoff_by_type.items():
        event_ids.extend(
            db.scalars(
                select(Event.event_id).where(
                    Event.event_type == event_type, Event.timestamp < cutoff
                )
            )
        )
    return event_ids


def _expired_snapshot_paths(
    db: Session, event_ids: list[str], cutoff: datetime
) -> tuple[list[str], int]:
    conditions = [SnapshotPath.created_at < cutoff]
    if event_ids:
        conditions.append(SnapshotPath.event_id.in_(event_ids))
    expired = or_(*conditions)
    paths = list(db.scalars(select(SnapshotPath.path).where(expired)))
    result = db.execute(delete(SnapshotPath).where(expired))
    return paths, result.rowcount or 0


def _event_snapshot_paths(db: Session, event_ids: list[str]) -> list[str]:
    if not event_ids:
        return []
    paths = []
    for metadata in db.scalars(
        select(Event.event_metadata).where(Event.event_id.in_(event_ids))
    ):
        if isinstance(metadata, dict):
            value = metadata.get("snapshot_path")
            if isinstance(value, str) and value:
                paths.append(value)
    return paths


def _delete_files(paths: list[str], snapshot_root: Path | None) -> int:
    if snapshot_root is None:
        raise ValueError("snapshot_root is required to delete snapshot files")
    deleted = 0
    for value in dict.fromkeys(paths):
        path = Path(value)
        if snapshot_root is not None and not path.resolve().is_relative_to(
            snapshot_root.resolve()
        ):
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not delete snapshot file %s: %s", path, exc)
            continue
        deleted += 1
    return deleted


def run_retention_cleanup(
    db: Session,
    *,
    now: datetime | None = None,
    snapshot_root: Path | None = None,
) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    default_cutoff = now - timedelta(days=get_settings().retention_default_max_days)
    cutoff_by_type = {
        config.event_type: now - timedelta(days=config.max_days)
        for config in db.scalars(
            select(RetentionConfig).where(RetentionConfig.enabled.is_(True))
        )
    }

    event_ids = _expired_event_ids(db, cutoff_by_type, default_cutoff)
    snapshot_paths, snapshots_deleted = _expired_snapshot_paths(
        db, event_ids, default_cutoff
    )
    files_deleted = _delete_files(
        snapshot_paths + _event_snapshot_paths(db, event_ids), snapshot_root
    )
    result = db.execute(delete(Event).where(Event.event_id.in_(event_ids)))
    db.commit()
    return {
        "events_deleted": result.rowcount or 0,
        "snapshots_deleted": snapshots_deleted,
        "files_deleted": files_deleted,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--now", type=datetime.fromisoformat)
    parser.add_argument("--snapshot-root", type=Path, required=True)
    args = parser.parse_args()
    with Session(get_engine()) as db:
        result = run_retention_cleanup(
            db, now=args.now, snapshot_root=args.snapshot_root
        )
    print(result)


if __name__ == "__main__":
    main()
