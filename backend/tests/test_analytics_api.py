from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.db.base import Base
from app.db.models import Alert, Event
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    user = MagicMock()
    user.user_id = "user-1"
    user.role = "admin"

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app), factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        engine.dispose()


def _dt(hour, minute=0):
    return datetime(2026, 11, 20, hour, minute, tzinfo=timezone.utc)


def test_analytics_counts_endpoints(client):
    http_client, factory = client
    with factory() as session:
        session.add_all(
            [
                Event(
                    event_id="e1",
                    camera_id="cam-1",
                    event_type="entered_zone",
                    class_id=1,
                    zone_id="zone-1",
                    timestamp=_dt(10, 5),
                ),
                Event(
                    event_id="e2",
                    camera_id="cam-1",
                    event_type="entered_zone",
                    class_id=1,
                    zone_id="zone-1",
                    timestamp=_dt(10, 45),
                ),
                Event(
                    event_id="e3",
                    camera_id="cam-2",
                    event_type="line_crossed",
                    class_id=2,
                    zone_id="zone-2",
                    timestamp=_dt(11, 5),
                ),
            ]
        )
        session.commit()

    over_time = http_client.get("/analytics/counts-over-time?bucket=hour")
    per_class = http_client.get("/analytics/counts-per-class")
    per_zone = http_client.get("/analytics/counts-per-zone")

    assert over_time.status_code == 200
    assert len(over_time.json()) == 2
    assert per_class.status_code == 200
    assert per_class.json() == [
        {"class_id": 1, "count": 2},
        {"class_id": 2, "count": 1},
    ]
    assert per_zone.status_code == 200
    assert per_zone.json() == [
        {"zone_id": "zone-1", "count": 2},
        {"zone_id": "zone-2", "count": 1},
    ]


def test_analytics_invalid_bucket_returns_400(client):
    http_client, _ = client
    response = http_client.get("/analytics/counts-over-time?bucket=week")
    assert response.status_code == 400
    assert "Unsupported bucket" in response.json()["detail"]


def test_analytics_alerts_per_day(client):
    http_client, factory = client
    with factory() as session:
        session.add_all(
            [
                Alert(
                    alert_id="a1",
                    camera_id="cam-1",
                    zone_id="zone-1",
                    rule_type="zone_entry",
                    event_type="entered_zone",
                    severity="warning",
                    status="active",
                    title="A",
                    description="d",
                    triggered_at=_dt(9),
                ),
                Alert(
                    alert_id="a2",
                    camera_id="cam-1",
                    zone_id="zone-1",
                    rule_type="zone_entry",
                    event_type="entered_zone",
                    severity="warning",
                    status="active",
                    title="B",
                    description="d",
                    triggered_at=_dt(12),
                ),
            ]
        )
        session.commit()

    response = http_client.get("/analytics/alerts-per-day?zone_id=zone-1")
    assert response.status_code == 200
    assert response.json() == [{"day": "2026-11-20", "count": 2}]


def test_analytics_requires_auth(unauthenticated_client):
    response = unauthenticated_client.get("/analytics/counts-over-time")
    assert response.status_code == 401

    assert unauthenticated_client.get("/analytics/zone-entry-exit").status_code == 401
    assert unauthenticated_client.get("/analytics/dwell-time").status_code == 401


def test_analytics_zone_entry_exit_and_dwell_time(client):
    http_client, factory = client
    with factory() as session:
        session.add_all(
            [
                Event(
                    event_id="ze1",
                    camera_id="cam-1",
                    event_type="entered_zone",
                    zone_id="zone-1",
                    timestamp=_dt(10, 0),
                ),
                Event(
                    event_id="ze2",
                    camera_id="cam-1",
                    event_type="exited_zone",
                    zone_id="zone-1",
                    timestamp=_dt(10, 1),
                ),
                Event(
                    event_id="ze3",
                    camera_id="cam-1",
                    event_type="entered_zone",
                    zone_id="zone-1",
                    timestamp=_dt(10, 2),
                ),
                Event(
                    event_id="ze4",
                    camera_id="cam-2",
                    event_type="entered_zone",
                    zone_id="zone-2",
                    timestamp=_dt(10, 3),
                ),
                Event(
                    event_id="d1",
                    camera_id="cam-1",
                    event_type="dwell_ended",
                    zone_id="zone-1",
                    timestamp=_dt(10, 4),
                    event_metadata={"dwell_duration_seconds": 4.0},
                ),
                Event(
                    event_id="d2",
                    camera_id="cam-1",
                    event_type="dwell_ended",
                    zone_id="zone-1",
                    timestamp=_dt(10, 5),
                    event_metadata={"dwell_duration_seconds": 2.0},
                ),
                Event(
                    event_id="d3",
                    camera_id="cam-2",
                    event_type="dwell_ended",
                    zone_id="zone-2",
                    timestamp=_dt(10, 6),
                    event_metadata={"dwell_duration_seconds": 5.0},
                ),
            ]
        )
        session.commit()

    entry_exit = http_client.get("/analytics/zone-entry-exit")
    dwell = http_client.get("/analytics/dwell-time")

    assert entry_exit.status_code == 200
    assert entry_exit.json() == [
        {"zone_id": "zone-1", "entries": 2, "exits": 1},
        {"zone_id": "zone-2", "entries": 1, "exits": 0},
    ]
    assert dwell.status_code == 200
    assert dwell.json() == [
        {
            "zone_id": "zone-1",
            "dwell_events": 2,
            "total_dwell_seconds": 6.0,
            "average_dwell_seconds": 3.0,
            "max_dwell_seconds": 4.0,
        },
        {
            "zone_id": "zone-2",
            "dwell_events": 1,
            "total_dwell_seconds": 5.0,
            "average_dwell_seconds": 5.0,
            "max_dwell_seconds": 5.0,
        },
    ]

    filtered = http_client.get("/analytics/zone-entry-exit?camera_id=cam-1")
    assert filtered.status_code == 200
    assert filtered.json() == [{"zone_id": "zone-1", "entries": 2, "exits": 1}]
