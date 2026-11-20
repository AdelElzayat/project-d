"""Redis event ingestion must persist the snapshot path emitted by the worker."""

from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.snapshot_path import SnapshotPath
from app.services import events as event_service


def _engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine


def _message(metadata: dict, event_id: str = "evt-snapshot-1") -> dict:
    return {
        "type": "event",
        "camera_id": "cam-001",
        "timestamp": datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc).isoformat(),
        "payload": {
            "event_id": event_id,
            "event_type": "entered_zone",
            "zone_id": "zone-1",
            "metadata": metadata,
        },
    }


def test_persist_message_links_snapshot_from_event_metadata(monkeypatch):
    engine = _engine()
    monkeypatch.setattr(event_service, "get_engine", lambda: engine)

    stored = event_service.persist_message(
        _message({"snapshot_path": "cv_worker/outputs/snapshots/evt-snapshot-1.jpg"})
    )
    assert stored is not None

    with sessionmaker(bind=engine)() as db:
        paths = db.scalars(select(SnapshotPath)).all()
    assert len(paths) == 1
    assert paths[0].event_id == "evt-snapshot-1"
    assert paths[0].camera_id == "cam-001"
    assert paths[0].path.endswith("evt-snapshot-1.jpg")
    engine.dispose()


def test_persist_message_without_snapshot_path_creates_no_snapshot_row(monkeypatch):
    engine = _engine()
    monkeypatch.setattr(event_service, "get_engine", lambda: engine)

    stored = event_service.persist_message(_message({"source": "analytics"}))
    assert stored is not None

    with sessionmaker(bind=engine)() as db:
        assert db.scalars(select(SnapshotPath)).all() == []
    engine.dispose()
