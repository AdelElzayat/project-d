from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.schemas.ws_messages import ServerMessage
from app.services.event_broadcaster import manager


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

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _alert_message(alert_id: str = "alert-1", **payload_overrides) -> dict:
    payload = {
        "alert_id": alert_id,
        "zone_id": "zone-1",
        "event_id": None,
        "rule_type": "zone_entry",
        "event_type": "entered_zone",
        "severity": "warning",
        "title": "Restricted zone activity",
        "description": "Track entered the zone.",
        "status": "active",
        "triggered_at": "2026-11-20T10:00:00Z",
        "track_id": 7,
        "source": "rule_engine",
    }
    payload.update(payload_overrides)
    return {
        "type": "alert",
        "camera_id": "cam-01",
        "timestamp": "2026-11-20T10:00:00Z",
        "payload": payload,
    }


def test_ingest_alert_broadcasts_and_lists_as_active(client: TestClient):
    with patch.object(manager, "broadcast", new_callable=AsyncMock) as broadcast:
        response = client.post("/alerts", json=_alert_message())

    assert response.status_code == 201
    assert response.json()["alert_id"] == "alert-1"
    assert response.json()["status"] == "active"
    broadcast.assert_awaited_once()
    message = broadcast.await_args.args[0]
    assert message["type"] == "alert"
    assert ServerMessage.model_validate(message).type.value == "alert"

    active = client.get("/alerts/active")
    assert active.status_code == 200
    assert [row["alert_id"] for row in active.json()] == ["alert-1"]
    assert client.get("/alerts/history").json() == []


def test_ingest_resolved_alert_is_historical(client: TestClient):
    response = client.post(
        "/alerts",
        json=_alert_message(
            "alert-3", status="resolved", resolved_at="2026-11-20T10:05:00Z"
        ),
    )
    assert response.status_code == 201
    assert client.get("/alerts/active").json() == []
    assert [row["alert_id"] for row in client.get("/alerts/history").json()] == [
        "alert-3"
    ]


def test_acknowledge_moves_alert_to_history(client: TestClient):
    client.post("/alerts", json=_alert_message("alert-1"))
    client.post("/alerts", json=_alert_message("alert-2"))

    response = client.post("/alerts/alert-1/acknowledge")
    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"

    assert {row["alert_id"] for row in client.get("/alerts/active").json()} == {
        "alert-2"
    }
    assert {row["alert_id"] for row in client.get("/alerts/history").json()} == {
        "alert-1"
    }
    assert client.post("/alerts/missing/acknowledge").status_code == 404


def test_ingest_rejects_invalid_alert(client: TestClient):
    message = _alert_message()
    message["payload"].pop("title")
    assert client.post("/alerts", json=message).status_code == 422


def test_rule_config_crud(client: TestClient):
    created = client.post(
        "/rules",
        json={
            "camera_id": "cam-01",
            "zone_id": "zone-1",
            "name": "Entrance",
            "rule_type": "zone_entry",
            "severity": "critical",
            "cooldown_ms": 5000,
            "metadata": {"note": "screened"},
        },
    )
    assert created.status_code == 201
    config_id = created.json()["config_id"]
    assert created.json()["metadata"] == {"note": "screened"}
    assert created.json()["severity"] == "critical"

    listed = client.get("/rules")
    assert listed.status_code == 200
    assert [row["name"] for row in listed.json()] == ["Entrance"]
    assert [
        row["name"] for row in client.get("/rules?camera_id=cam-01").json()
    ] == ["Entrance"]
    assert client.get(f"/rules/{config_id}").status_code == 200

    updated = client.patch(f"/rules/{config_id}", json={"enabled": False})
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False

    assert client.delete(f"/rules/{config_id}").status_code == 204
    assert client.get(f"/rules/{config_id}").status_code == 404


def test_rule_config_requires_threshold_for_threshold_rules(client: TestClient):
    response = client.post(
        "/rules",
        json={"camera_id": "cam-01", "name": "Crowd", "rule_type": "count_threshold"},
    )
    assert response.status_code == 422
