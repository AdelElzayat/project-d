"""Repeatable, isolated benchmark for Week 6 analytics indexes.

Creates a temporary SQLite database, seeds a realistic volume of events and
alerts, creates the same indexes as the Week 6 Alembic migration, and reports
elapsed time plus query plans for the analytics query shapes used by the
backend. No project database is modified.

Usage (from the repository root):
    py scripts/benchmark_db_queries.py --events 50000 --alerts 5000 \
        --output docs/week6_db_index_benchmark.json
"""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DDL = """
CREATE TABLE events (
    event_id TEXT PRIMARY KEY,
    camera_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    zone_id TEXT,
    class_id INTEGER,
    event_metadata TEXT
);
CREATE TABLE alerts (
    alert_id TEXT PRIMARY KEY,
    camera_id TEXT NOT NULL,
    zone_id TEXT,
    triggered_at TEXT NOT NULL
);
"""

INDEXES = [
    "CREATE INDEX ix_events_camera_timestamp ON events (camera_id, timestamp)",
    "CREATE INDEX ix_events_event_type_timestamp ON events (event_type, timestamp)",
    "CREATE INDEX ix_events_zone_timestamp ON events (zone_id, timestamp)",
    "CREATE INDEX ix_events_class_timestamp ON events (class_id, timestamp)",
    "CREATE INDEX ix_alerts_triggered_at ON alerts (triggered_at)",
    "CREATE INDEX ix_alerts_camera_triggered_at ON alerts (camera_id, triggered_at)",
    "CREATE INDEX ix_alerts_day ON alerts (date(triggered_at))",
]

QUERIES = {
    "counts_over_time_camera_window": """
        SELECT date(timestamp) AS bucket, count(*)
        FROM events
        WHERE camera_id = ? AND timestamp >= ? AND timestamp < ?
        GROUP BY bucket ORDER BY bucket
    """,
    "counts_per_class": """
        SELECT class_id, count(*) FROM events
        WHERE class_id IS NOT NULL AND camera_id = ?
        GROUP BY class_id ORDER BY class_id
    """,
    "counts_per_zone": """
        SELECT zone_id, count(*) FROM events
        WHERE zone_id IS NOT NULL AND camera_id = ?
        GROUP BY zone_id ORDER BY zone_id
    """,
    "alerts_per_day": """
        SELECT date(triggered_at) AS day, count(*)
        FROM alerts WHERE triggered_at >= ? AND triggered_at < ?
        GROUP BY day ORDER BY day
    """,
}


def seed(connection: sqlite3.Connection, events: int, alerts: int) -> None:
    rng = random.Random(20261120)
    start = datetime(2026, 10, 1, tzinfo=timezone.utc)
    cameras = [f"cam-{index:03d}" for index in range(8)]
    zones = [f"zone-{index}" for index in range(12)]
    event_types = ["entered_zone", "exited_zone", "count_increment", "dwell_started"]

    event_rows = []
    for index in range(events):
        stamp = start + timedelta(seconds=rng.randrange(0, 50 * 24 * 3600))
        event_rows.append(
            (
                f"evt-{index:07d}",
                rng.choice(cameras),
                stamp.isoformat(),
                rng.choice(event_types),
                rng.choice(zones),
                rng.choice([0, 1, 2, 5]),
                "{}",
            )
        )
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)", event_rows
    )

    alert_rows = []
    for index in range(alerts):
        stamp = start + timedelta(seconds=rng.randrange(0, 50 * 24 * 3600))
        alert_rows.append(
            (
                f"alert-{index:07d}",
                rng.choice(cameras),
                rng.choice(zones),
                stamp.isoformat(),
            )
        )
    connection.executemany("INSERT INTO alerts VALUES (?, ?, ?, ?)", alert_rows)
    connection.commit()


def measure(connection: sqlite3.Connection, events: int, alerts: int) -> dict:
    since = datetime(2026, 11, 1, tzinfo=timezone.utc).isoformat()
    until = datetime(2026, 11, 20, tzinfo=timezone.utc).isoformat()
    params = {
        "counts_over_time_camera_window": ("cam-001", since, until),
        "counts_per_class": ("cam-001",),
        "counts_per_zone": ("cam-001",),
        "alerts_per_day": (since, until),
    }
    results = {}
    for name, sql in QUERIES.items():
        values = params[name]
        plan = [
            {"id": row[0], "parent": row[1], "notused": row[2], "detail": row[3]}
            for row in connection.execute(
                "EXPLAIN QUERY PLAN " + sql, values
            ).fetchall()
        ]
        started = time.perf_counter()
        rows = connection.execute(sql, values).fetchall()
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        results[name] = {
            "rows_returned": len(rows),
            "elapsed_ms": elapsed_ms,
            "query_plan": plan,
            "uses_index": any(
                "USING" in detail["detail"] and "INDEX" in detail["detail"]
                for detail in plan
            ),
        }
    results["_dataset"] = {"events": events, "alerts": alerts}
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=50_000)
    parser.add_argument("--alerts", type=int, default=5_000)
    parser.add_argument(
        "--output",
        default="docs/week6_db_index_benchmark.json",
        help="JSON result path (relative to repository root or absolute)",
    )
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="week6-db-bench-") as directory:
        database = Path(directory) / "benchmark.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.executescript(DDL)
            seed(connection, args.events, args.alerts)
            for statement in INDEXES:
                connection.execute(statement)
            connection.commit()
            results = measure(connection, args.events, args.alerts)
        finally:
            connection.close()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    for name in QUERIES:
        print(f"{name}: {results[name]['elapsed_ms']} ms, "
              f"index={results[name]['uses_index']}")


if __name__ == "__main__":
    main()
