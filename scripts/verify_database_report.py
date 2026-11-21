import argparse
import csv
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.base import Base
from app.db.models import (
    Alert,
    Camera,
    Event,
    Line,
    RetentionConfig,
    Role,
    SnapshotPath,
    User,
    Zone,
)
from app.repositories.analytics import (
    alerts_per_day,
    counts_over_time,
    counts_per_class,
    counts_per_zone,
    dwell_time_analytics,
    zone_entry_exit_analytics,
)
from app.repositories.events import event_stats, list_events_filtered
from app.services.retention import run_retention_cleanup

NOW = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
CAMERA_ENTRANCE = "cam-entrance"
CAMERA_YARD = "cam-yard"
ZONE_ENTRANCE = "zone-entrance-east"
ZONE_YARD = "zone-yard-north"
LINE_ENTRANCE = "line-entrance-gate"
LINE_YARD = "line-yard-lane"


def _stamp(day, hour, minute=0):
    return datetime(2026, day // 100, day % 100, hour, minute, tzinfo=timezone.utc)


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _write_csv(path, fieldnames, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _event_rows(snapshot_root):
    return [
        {
            "event_id": "ev-entrance-entry",
            "camera_id": CAMERA_ENTRANCE,
            "timestamp": _stamp(1121, 8, 5),
            "event_type": "entered_zone",
            "zone_id": ZONE_ENTRANCE,
            "class_id": 0,
            "event_metadata": {
                "snapshot_path": str(snapshot_root / "ev-entrance-entry.jpg")
            },
        },
        {
            "event_id": "ev-entrance-exit",
            "camera_id": CAMERA_ENTRANCE,
            "timestamp": _stamp(1121, 8, 15),
            "event_type": "exited_zone",
            "zone_id": ZONE_ENTRANCE,
            "class_id": 0,
        },
        {
            "event_id": "ev-entrance-count",
            "camera_id": CAMERA_ENTRANCE,
            "timestamp": _stamp(1121, 9, 5),
            "event_type": "count_increment",
            "zone_id": ZONE_ENTRANCE,
            "class_id": 0,
        },
        {
            "event_id": "ev-entrance-dwell",
            "camera_id": CAMERA_ENTRANCE,
            "timestamp": _stamp(1120, 16, 30),
            "event_type": "dwell_ended",
            "zone_id": ZONE_ENTRANCE,
            "class_id": 2,
            "event_metadata": {"dwell_duration_seconds": 4.0},
        },
        {
            "event_id": "ev-entrance-expired",
            "camera_id": CAMERA_ENTRANCE,
            "timestamp": _stamp(1001, 10),
            "event_type": "entered_zone",
            "zone_id": ZONE_ENTRANCE,
            "class_id": 2,
            "event_metadata": {
                "snapshot_path": str(snapshot_root / "ev-entrance-expired.jpg")
            },
        },
        {
            "event_id": "ev-yard-entry",
            "camera_id": CAMERA_YARD,
            "timestamp": _stamp(1121, 10, 5),
            "event_type": "entered_zone",
            "zone_id": ZONE_YARD,
            "class_id": 2,
            "event_metadata": {"snapshot_path": str(snapshot_root / "ev-yard-entry.jpg")},
        },
        {
            "event_id": "ev-yard-exit",
            "camera_id": CAMERA_YARD,
            "timestamp": _stamp(1121, 10, 25),
            "event_type": "exited_zone",
            "zone_id": ZONE_YARD,
            "class_id": 2,
        },
        {
            "event_id": "ev-yard-count",
            "camera_id": CAMERA_YARD,
            "timestamp": _stamp(1121, 11, 5),
            "event_type": "count_increment",
            "zone_id": ZONE_YARD,
            "class_id": 2,
        },
        {
            "event_id": "ev-yard-expired",
            "camera_id": CAMERA_YARD,
            "timestamp": _stamp(1120, 8),
            "event_type": "dwell_ended",
            "zone_id": ZONE_YARD,
            "class_id": 2,
            "event_metadata": {
                "dwell_duration_seconds": 3.0,
                "snapshot_path": str(snapshot_root / "ev-yard-expired.jpg"),
            },
        },
    ]


def seed_database(db, snapshot_root):
    db.add_all(
        [
            Role(name="admin", description="Full access to all resources"),
            User(
                user_id="user-1",
                username="db-report",
                email="db-report@example.com",
                password_hash="local-verification-only",
                role="admin",
            ),
            Camera(
                camera_id=CAMERA_ENTRANCE,
                user_id="user-1",
                name="Entrance",
                stream_url="rtsp://example.local/entrance",
            ),
            Camera(
                camera_id=CAMERA_YARD,
                user_id="user-1",
                name="Yard",
                stream_url="rtsp://example.local/yard",
            ),
            Zone(
                zone_id=ZONE_ENTRANCE,
                camera_id=CAMERA_ENTRANCE,
                name="Entrance East",
                rule_type="zone_entry",
                enabled=True,
            ),
            Zone(
                zone_id=ZONE_YARD,
                camera_id=CAMERA_YARD,
                name="Yard North",
                rule_type="zone_entry",
                enabled=True,
            ),
            Line(
                line_id=LINE_ENTRANCE,
                camera_id=CAMERA_ENTRANCE,
                name="Entrance Gate",
                rule_type="line_crossing",
                enabled=True,
            ),
            Line(
                line_id=LINE_YARD,
                camera_id=CAMERA_YARD,
                name="Yard Lane",
                rule_type="line_crossing",
                enabled=True,
            ),
            Alert(
                alert_id="alert-entrance",
                camera_id=CAMERA_ENTRANCE,
                zone_id=ZONE_ENTRANCE,
                event_type="entered_zone",
                rule_type="zone_entry",
                severity="warning",
                title="Entrance entry",
                description="Entrance zone entry",
                triggered_at=_stamp(1121, 8, 6),
            ),
            Alert(
                alert_id="alert-yard",
                camera_id=CAMERA_YARD,
                zone_id=ZONE_YARD,
                event_type="entered_zone",
                rule_type="zone_entry",
                severity="warning",
                title="Yard entry",
                description="Yard zone entry",
                triggered_at=_stamp(1121, 10, 6),
            ),
            RetentionConfig(event_type="dwell_ended", max_days=1, enabled=True),
            SnapshotPath(
                snapshot_id="sp-expired",
                camera_id=CAMERA_ENTRANCE,
                event_id="ev-entrance-expired",
                path=str(snapshot_root / "sp-expired.jpg"),
                created_at=_stamp(1001, 10),
            ),
            SnapshotPath(
                snapshot_id="sp-kept",
                camera_id=CAMERA_YARD,
                event_id="ev-yard-entry",
                path=str(snapshot_root / "sp-kept.jpg"),
                created_at=_stamp(1121, 10, 5),
            ),
        ]
    )
    event_rows = _event_rows(snapshot_root)
    db.add_all([Event(**row) for row in event_rows])
    db.commit()
    paths = {Path(row["event_metadata"]["snapshot_path"]) for row in event_rows if "snapshot_path" in row.get("event_metadata", {})}
    paths.update(
        {Path(row.path) for row in db.scalars(select(SnapshotPath))}
    )
    for path in paths:
        path.write_bytes(b"snapshot")
    return event_rows


def verify_multi_camera(db, event_rows):
    expected_by_camera = Counter(row["camera_id"] for row in event_rows)
    expected_by_type = Counter(row["event_type"] for row in event_rows)
    all_stats = event_stats(db)
    assert all_stats["by_camera"] == dict(expected_by_camera)
    assert all_stats["by_type"] == dict(expected_by_type)
    assert all_stats["total"] == len(event_rows)

    for camera_id, expected in expected_by_camera.items():
        stats = event_stats(db, camera_id=camera_id)
        assert stats["total"] == expected
        assert stats["by_camera"] == {camera_id: expected}
        assert sum(stats["by_type"].values()) == expected
        events = list_events_filtered(db, camera_id=camera_id, limit=1000)
        assert len(events) == expected
        assert {event.camera_id for event in events} == {camera_id}

    for camera_id, zone_id in (
        (CAMERA_ENTRANCE, ZONE_ENTRANCE),
        (CAMERA_YARD, ZONE_YARD),
    ):
        other_zone = ZONE_YARD if camera_id == CAMERA_ENTRANCE else ZONE_ENTRANCE
        assert [row["zone_id"] for row in counts_per_zone(db, camera_id=camera_id)] == [zone_id]
        assert [
            row["zone_id"] for row in zone_entry_exit_analytics(db, camera_id=camera_id)
        ] == [zone_id]
        assert [row["zone_id"] for row in dwell_time_analytics(db, camera_id=camera_id)] == [zone_id]
        assert all(
            row["zone_id"] != other_zone
            for query in (counts_per_zone, zone_entry_exit_analytics, dwell_time_analytics)
            for row in query(db, camera_id=camera_id)
        )
        assert len(alerts_per_day(db, camera_id=camera_id)) == 1

    for query, key in ((counts_per_class, "class_id"), (counts_per_zone, "zone_id")):
        all_counts = Counter({str(row[key]): row["count"] for row in query(db)})
        per_camera_counts = Counter()
        for camera_id in expected_by_camera:
            per_camera_counts.update(
                {str(row[key]): row["count"] for row in query(db, camera_id=camera_id)}
            )
        assert all_counts == per_camera_counts
    all_hours = counts_over_time(db, bucket="hour")
    per_camera_hours = [
        row
        for camera_id in expected_by_camera
        for row in counts_over_time(db, camera_id=camera_id, bucket="hour")
    ]
    assert sum(row["count"] for row in all_hours) == sum(row["count"] for row in per_camera_hours)


def event_result_rows(event_rows):
    return [
        {
            "event_id": row["event_id"],
            "camera_id": row["camera_id"],
            "timestamp": _iso(row["timestamp"]),
            "event_type": row["event_type"],
            "zone_id": row["zone_id"],
            "class_id": "" if row["class_id"] is None else row["class_id"],
        }
        for row in event_rows
    ]


def camera_result_rows(db):
    rows = []
    for camera_id in (CAMERA_ENTRANCE, CAMERA_YARD):
        rows.append(
            {
                "camera_id": camera_id,
                "events": event_stats(db, camera_id=camera_id)["total"],
                "alerts": sum(row["count"] for row in alerts_per_day(db, camera_id=camera_id)),
                "zones": db.scalar(
                    select(func.count()).select_from(Zone).where(Zone.camera_id == camera_id)
                ),
                "lines": db.scalar(
                    select(func.count()).select_from(Line).where(Line.camera_id == camera_id)
                ),
            }
        )
    return rows


def analytics_result_rows(db):
    rows = []

    def add(camera_id, metric, group_key, value):
        rows.append(
            {
                "camera_id": camera_id,
                "metric": metric,
                "group_key": str(group_key),
                "value": value,
            }
        )

    for camera_id in ("all", CAMERA_ENTRANCE, CAMERA_YARD):
        scope = None if camera_id == "all" else camera_id
        stats = event_stats(db, camera_id=scope)
        add(camera_id, "events_total", "all", stats["total"])
        for event_type, count in sorted(stats["by_type"].items()):
            add(camera_id, "events_by_type", event_type, count)
        for row in counts_per_class(db, camera_id=scope):
            add(camera_id, "counts_per_class", row["class_id"], row["count"])
        for row in counts_per_zone(db, camera_id=scope):
            add(camera_id, "counts_per_zone", row["zone_id"], row["count"])
        for row in counts_over_time(db, camera_id=scope, bucket="hour"):
            add(camera_id, "counts_per_hour", _iso(row["bucket_start"]), row["count"])
        for row in zone_entry_exit_analytics(db, camera_id=scope):
            add(camera_id, "zone_entries", row["zone_id"], row["entries"])
            add(camera_id, "zone_exits", row["zone_id"], row["exits"])
        for row in dwell_time_analytics(db, camera_id=scope):
            add(camera_id, "dwell_events", row["zone_id"], row["dwell_events"])
            add(camera_id, "dwell_total_seconds", row["zone_id"], row["total_dwell_seconds"])
            add(camera_id, "dwell_average_seconds", row["zone_id"], row["average_dwell_seconds"])
            add(camera_id, "dwell_max_seconds", row["zone_id"], row["max_dwell_seconds"])
        for row in alerts_per_day(db, camera_id=scope):
            add(camera_id, "alerts_per_day", row["day"], row["count"])
    return rows


def verify_retention(db, snapshot_root, event_rows):
    def scalar(model):
        return db.scalar(select(func.count()).select_from(model))

    expected_deleted = Counter()
    default_max_days = get_settings().retention_default_max_days
    for row in event_rows:
        age_days = (NOW - row["timestamp"]).total_seconds() / 86400
        limit = 1 if row["event_type"] == "dwell_ended" else default_max_days
        if age_days > limit:
            expected_deleted[row["camera_id"]] += 1

    before_events = scalar(Event)
    before_snapshots = scalar(SnapshotPath)
    before_files = len(list(snapshot_root.glob("*.jpg")))
    result = run_retention_cleanup(db, now=NOW, snapshot_root=snapshot_root)
    after_events = scalar(Event)
    after_snapshots = scalar(SnapshotPath)
    after_files = len(list(snapshot_root.glob("*.jpg")))
    remaining_by_camera = Counter(row.camera_id for row in db.scalars(select(Event)))

    assert result["events_deleted"] == sum(expected_deleted.values())
    assert before_events - after_events == result["events_deleted"]
    assert before_snapshots - after_snapshots == result["snapshots_deleted"]
    assert before_files - after_files == result["files_deleted"]
    assert remaining_by_camera == Counter(
        {camera_id: expected_by_camera - expected_deleted[camera_id] for camera_id, expected_by_camera in Counter(row["camera_id"] for row in event_rows).items()}
    )
    assert not (snapshot_root / "sp-expired.jpg").exists()
    assert not (snapshot_root / "ev-entrance-expired.jpg").exists()
    assert not (snapshot_root / "ev-yard-expired.jpg").exists()
    assert (snapshot_root / "sp-kept.jpg").exists()
    remaining = {row.event_id for row in db.scalars(select(Event))}
    assert "ev-entrance-expired" not in remaining
    assert "ev-yard-expired" not in remaining
    assert "ev-yard-entry" in remaining

    rows = []
    for camera_id in (CAMERA_ENTRANCE, CAMERA_YARD):
        before = sum(1 for row in event_rows if row["camera_id"] == camera_id)
        rows.append(
            {
                "check": f"events_{camera_id}",
                "before": before,
                "after": remaining_by_camera[camera_id],
                "expected_after": before - expected_deleted[camera_id],
                "status": "PASS",
            }
        )
    rows.extend(
        [
            {
                "check": "events_total",
                "before": before_events,
                "after": after_events,
                "expected_after": len(event_rows) - sum(expected_deleted.values()),
                "status": "PASS",
            },
            {
                "check": "snapshot_paths",
                "before": before_snapshots,
                "after": after_snapshots,
                "expected_after": before_snapshots - result["snapshots_deleted"],
                "status": "PASS",
            },
            {
                "check": "snapshot_files",
                "before": before_files,
                "after": after_files,
                "expected_after": before_files - result["files_deleted"],
                "status": "PASS",
            },
            {
                "check": "events_deleted",
                "before": 0,
                "after": result["events_deleted"],
                "expected_after": sum(expected_deleted.values()),
                "status": "PASS",
            },
            {
                "check": "snapshots_deleted",
                "before": 0,
                "after": result["snapshots_deleted"],
                "expected_after": before_snapshots - after_snapshots,
                "status": "PASS",
            },
            {
                "check": "files_deleted",
                "before": 0,
                "after": result["files_deleted"],
                "expected_after": before_files - after_files,
                "status": "PASS",
            },
        ]
    )
    return result, rows


def main():
    parser = argparse.ArgumentParser(
        description="Verify multi-camera data and retention, then export report CSV tables."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "docs",
        help="Directory for exported CSV tables (defaults to docs/).",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db, tempfile.TemporaryDirectory(prefix="database-report-") as snapshot_dir:
        snapshot_root = Path(snapshot_dir)
        event_rows = seed_database(db, snapshot_root)
        verify_multi_camera(db, event_rows)
        _write_csv(
            args.output_dir / "database_result_cameras.csv",
            ["camera_id", "events", "alerts", "zones", "lines"],
            camera_result_rows(db),
        )
        _write_csv(
            args.output_dir / "database_result_events.csv",
            ["event_id", "camera_id", "timestamp", "event_type", "zone_id", "class_id"],
            event_result_rows(event_rows),
        )
        _write_csv(
            args.output_dir / "database_result_analytics.csv",
            ["camera_id", "metric", "group_key", "value"],
            analytics_result_rows(db),
        )
        result, retention_rows = verify_retention(db, snapshot_root, event_rows)
        _write_csv(
            args.output_dir / "database_result_retention.csv",
            ["check", "before", "after", "expected_after", "status"],
            retention_rows,
        )
    engine.dispose()
    print(f"multi-camera verification: PASS ({len(event_rows)} events, 2 cameras)")
    print(f"retention verification: PASS ({result})")
    print(f"report tables written to {args.output_dir}")


if __name__ == "__main__":
    main()
