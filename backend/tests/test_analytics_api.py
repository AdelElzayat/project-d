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
