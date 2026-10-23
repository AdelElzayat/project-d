import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
for path in (str(BACKEND), str(ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Event, RetentionContig, SnapshotPath
from app.repositories.events import create_event, create_retention_contig, get_event, list_events
from app.repositories.snapshot_paths import create_snapshot_path, get_snapshot_path


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine):
    TestingSession = sessionmaker(bind=engine, expire_on_commit=False)
    session = TestingSession()
    yield session
    session.close()


def _synthetic_event(event_id: str = "synthetic-event-001", **kwargs) -> dict:
    ts = kwargs.pop("timestamp", datetime(2026, 10, 23, 0, 0, 0, tzinfo=timezone.utc))
    return {
        "event_id": event_id,
        "camera_id": "cam-001",
        "event_type": "synthetic_event",
        "timestamp": ts,
        "event_metadata": {"test": "data"},
        **kwargs,
    }


def test_create_event_insertion(db_session):
    event = create_event(db_session, _synthetic_event())
    assert event.event_id == "synthetic-event-001"
    assert event.camera_id == "cam-001"
    assert event.event_type == "synthetic_event"
    assert event.event_metadata == {"test": "data"}


def test_get_event(db_session):
    event = create_event(db_session, _synthetic_event())
    retrieved = get_event(db_session, event.event_id)
    assert retrieved is not None
    assert retrieved.event_id == event.event_id


def test_list_events(db_session):
    create_event(db_session, _synthetic_event("ev-1"))
    create_event(db_session, _synthetic_event("ev-2"))
    create_event(db_session, _synthetic_event("ev-3"))
    events = list_events(db_session, limit=2)
    assert len(events) == 2
    assert {e.event_id for e in events} == {"ev-1", "ev-2"}


def test_create_snapshot_path_insertion(db_session):
    snapshot = create_snapshot_path(
        db_session,
        {
            "snapshot_id": "snapshot-001",
            "camera_id": "cam-001",
            "event_id": "synthetic-event-001",
            "path": "/tmp/snapshot-001.jpg",
            "frame_number": 100,
            "metadata": {"source": "test"},
        },
    )
    assert snapshot.snapshot_id == "snapshot-001"
    assert snapshot.camera_id == "cam-001"
    assert snapshot.path == "/tmp/snapshot-001.jpg"


def test_get_snapshot_path(db_session):
    create_snapshot_path(
        db_session,
        {
            "snapshot_id": "snapshot-002",
            "camera_id": "cam-001",
            "path": "/tmp/snapshot-002.jpg",
        },
    )
    retrieved = get_snapshot_path(db_session, "snapshot-002")
    assert retrieved is not None
    assert retrieved.snapshot_id == "snapshot-002"


def test_create_retention_contig_insertion(db_session):
    contig = create_retention_contig(
        db_session,
        {
            "contig_id": "contig-001",
            "camera_id": "cam-001",
            "start_event_id": "synthetic-event-001",
            "start_timestamp": datetime(2026, 10, 23, 0, 0, 0, tzinfo=timezone.utc),
            "status": "active",
            "metadata": {"action": "test"},
        },
    )
    assert contig.contig_id == "contig-001"
    assert contig.camera_id == "cam-001"
    assert contig.start_event_id == "synthetic-event-001"
    assert contig.status == "active"
