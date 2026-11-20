from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.models import Alert, Event, RetentionConfig, SnapshotPath
from app.repositories.analytics import (
    alerts_per_day,
    counts_over_time,
    counts_per_class,
    counts_per_zone,
    dwell_time_analytics,
    zone_entry_exit_analytics,
)
from app.services.retention import run_retention_cleanup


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
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    session = testing_session()
    yield session
    session.close()


def _dt(year, month, day, hour=0, minute=0, second=0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


def _event(event_id, timestamp, **kwargs) -> Event:
    data = {
        "event_id": event_id,
        "camera_id": "cam-001",
        "event_type": "entered_zone",
        "timestamp": timestamp,
    }
    data.update(kwargs)
    return Event(**data)


def _alert(alert_id, triggered_at, **kwargs) -> Alert:
    data = {
        "alert_id": alert_id,
        "camera_id": "cam-001",
        "rule_type": "zone_entry",
        "event_type": "entered_zone",
        "severity": "warning",
        "status": "active",
        "title": "Alert",
        "description": "description",
        "triggered_at": triggered_at,
    }
    data.update(kwargs)
    return Alert(**data)


def test_counts_over_time_buckets_by_hour_and_filters(db_session):
    db_session.add_all(
        [
            _event("e1", _dt(2026, 11, 20, 10, 5)),
            _event("e2", _dt(2026, 11, 20, 10, 45)),
            _event("e3", _dt(2026, 11, 20, 11, 5)),
            _event("e4", _dt(2026, 11, 20, 10, 5), camera_id="cam-002"),
        ]
    )
    db_session.commit()

    assert counts_over_time(db_session) == [
        {"bucket_start": _dt(2026, 11, 20, 10).replace(tzinfo=None), "count": 3},
        {"bucket_start": _dt(2026, 11, 20, 11).replace(tzinfo=None), "count": 1},
    ]
    assert counts_over_time(
        db_session,
        since=_dt(2026, 11, 20, 10),
        until=_dt(2026, 11, 20, 11),
        camera_id="cam-001",
    ) == [{"bucket_start": _dt(2026, 11, 20, 10).replace(tzinfo=None), "count": 2}]
    assert counts_over_time(db_session, bucket="minute") == [
        {"bucket_start": _dt(2026, 11, 20, 10, 5).replace(tzinfo=None), "count": 2},
        {"bucket_start": _dt(2026, 11, 20, 10, 45).replace(tzinfo=None), "count": 1},
        {"bucket_start": _dt(2026, 11, 20, 11, 5).replace(tzinfo=None), "count": 1},
    ]
    assert counts_over_time(db_session, bucket="day") == [
        {"bucket_start": _dt(2026, 11, 20).replace(tzinfo=None), "count": 4}
    ]
    with pytest.raises(ValueError):
        counts_over_time(db_session, bucket="week")


def test_counts_per_class_and_zone(db_session):
    db_session.add_all(
        [
            _event("e1", _dt(2026, 11, 20, 10), class_id=1, zone_id="z1"),
            _event("e2", _dt(2026, 11, 20, 11), class_id=1, zone_id="z1"),
            _event("e3", _dt(2026, 11, 20, 12), class_id=2, zone_id="z2"),
            _event("e4", _dt(2026, 11, 20, 13)),
        ]
    )
    db_session.commit()

    assert counts_per_class(db_session) == [
        {"class_id": 1, "count": 2},
        {"class_id": 2, "count": 1},
    ]
    assert counts_per_zone(db_session) == [
        {"zone_id": "z1", "count": 2},
        {"zone_id": "z2", "count": 1},
    ]
    assert counts_per_class(db_session, since=_dt(2026, 11, 20, 12)) == [
        {"class_id": 2, "count": 1}
    ]


def test_alerts_per_day(db_session):
    db_session.add_all(
        [
            _alert("a1", _dt(2026, 11, 19, 9), zone_id="z1"),
            _alert("a2", _dt(2026, 11, 20, 10), zone_id="z1"),
            _alert("a3", _dt(2026, 11, 20, 15), zone_id="z2", camera_id="cam-002"),
        ]
    )
    db_session.commit()

    assert alerts_per_day(db_session) == [
        {"day": "2026-11-19", "count": 1},
        {"day": "2026-11-20", "count": 2},
    ]
    assert alerts_per_day(db_session, zone_id="z1") == [
        {"day": "2026-11-19", "count": 1},
        {"day": "2026-11-20", "count": 1},
    ]
    assert alerts_per_day(db_session, camera_id="cam-002") == [
        {"day": "2026-11-20", "count": 1}
    ]


def test_retention_cleanup_removes_expired_events_snapshots_and_files(
    db_session, tmp_path: Path
):
    snapshot_dir = tmp_path / "snapshots"
    snapshot_dir.mkdir()
    old_file = snapshot_dir / "old.jpg"
    orphan_file = snapshot_dir / "orphan.jpg"
    metadata_file = snapshot_dir / "metadata.jpg"
    kept_file = snapshot_dir / "kept.jpg"
    for file in (old_file, orphan_file, metadata_file, kept_file):
        file.write_bytes(b"jpeg")

    db_session.add(
        RetentionConfig(event_type="old_kind", max_days=1, enabled=True)
    )
    db_session.add_all(
        [
            _event("expired", _dt(2026, 11, 18, 10), event_type="old_kind"),
            _event(
                "expired-default",
                _dt(2026, 10, 1, 10),
                event_metadata={"snapshot_path": str(metadata_file)},
            ),
            _event("recent", _dt(2026, 11, 20, 9)),
        ]
    )
    db_session.add_all(
        [
            SnapshotPath(
                event_id="expired",
                camera_id="cam-001",
                path=str(old_file),
                created_at=_dt(2026, 11, 18, 10),
            ),
            SnapshotPath(
                camera_id="cam-001",
                path=str(orphan_file),
                created_at=_dt(2026, 10, 1, 10),
            ),
            SnapshotPath(
                event_id="recent",
                camera_id="cam-001",
                path=str(kept_file),
                created_at=_dt(2026, 11, 20, 9),
            ),
        ]
    )
    db_session.commit()

    result = run_retention_cleanup(
        db_session, now=_dt(2026, 11, 20, 12), snapshot_root=tmp_path
    )

    assert result == {
        "events_deleted": 2,
        "snapshots_deleted": 2,
        "files_deleted": 3,
    }
    assert [row.event_id for row in db_session.scalars(select(Event))] == ["recent"]
    assert len(db_session.scalars(select(SnapshotPath)).all()) == 1
    assert not old_file.exists()
    assert not orphan_file.exists()
    assert not metadata_file.exists()
    assert kept_file.exists()


def test_zone_entry_exit_and_dwell_time_analytics(db_session):
    db_session.add_all(
        [
            _event("ze1", _dt(2026, 11, 20, 10, 0), event_type="entered_zone", zone_id="z1"),
            _event("ze2", _dt(2026, 11, 20, 10, 1), event_type="exited_zone", zone_id="z1"),
            _event("ze3", _dt(2026, 11, 20, 10, 2), event_type="entered_zone", zone_id="z1"),
            _event(
                "ze4",
                _dt(2026, 11, 20, 10, 3),
                event_type="entered_zone",
                zone_id="z2",
                camera_id="cam-002",
            ),
            _event(
                "d1",
                _dt(2026, 11, 20, 10, 4),
                event_type="dwell_ended",
                zone_id="z1",
                event_metadata={"dwell_duration_seconds": 4.0},
            ),
            _event(
                "d2",
                _dt(2026, 11, 20, 10, 5),
                event_type="dwell_ended",
                zone_id="z1",
                event_metadata={"dwell_duration_seconds": 2.0},
            ),
            _event(
                "d3",
                _dt(2026, 11, 20, 10, 6),
                event_type="dwell_ended",
                zone_id="z2",
                camera_id="cam-002",
                event_metadata={"dwell_duration_seconds": 5.0},
            ),
        ]
    )
    db_session.commit()

    assert zone_entry_exit_analytics(db_session) == [
        {"zone_id": "z1", "entries": 2, "exits": 1},
        {"zone_id": "z2", "entries": 1, "exits": 0},
    ]
    assert zone_entry_exit_analytics(db_session, camera_id="cam-001") == [
        {"zone_id": "z1", "entries": 2, "exits": 1}
    ]
    assert dwell_time_analytics(db_session) == [
        {
            "zone_id": "z1",
            "dwell_events": 2,
            "total_dwell_seconds": 6.0,
            "average_dwell_seconds": 3.0,
            "max_dwell_seconds": 4.0,
        },
        {
            "zone_id": "z2",
            "dwell_events": 1,
            "total_dwell_seconds": 5.0,
            "average_dwell_seconds": 5.0,
            "max_dwell_seconds": 5.0,
        },
    ]
    assert dwell_time_analytics(db_session, camera_id="cam-002") == [
        {
            "zone_id": "z2",
            "dwell_events": 1,
            "total_dwell_seconds": 5.0,
            "average_dwell_seconds": 5.0,
            "max_dwell_seconds": 5.0,
        }
    ]


def test_retention_delete_files_requires_snapshot_root(db_session, tmp_path: Path):
    db_session.add(_event("expired", _dt(2026, 10, 1, 10)))
    db_session.commit()

    with pytest.raises(ValueError, match="snapshot_root is required"):
        run_retention_cleanup(db_session, now=_dt(2026, 11, 20, 12))
