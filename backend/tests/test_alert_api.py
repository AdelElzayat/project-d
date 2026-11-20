from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as app_main
from app.api.auth import get_current_user
from app.db.base import Base
from app.db.models.alert import Alert
from app.db.session import get_db
from app.main import app
from app.schemas.ws_messages import ServerMessage
from app.services import alerts as alert_service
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

    user = MagicMock()
    user.user_id = "user-1"
    user.role = "admin"

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app), user
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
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


def test_ingest_alert_broadcasts_and_lists_as_active(client):
    http_client, _ = client
    with patch.object(manager, "broadcast", new_callable=AsyncMock) as broadcast:
        response = http_client.post("/alerts", json=_alert_message())

    assert response.status_code == 201
    assert response.json()["alert_id"] == "alert-1"
    assert response.json()["status"] == "active"
    broadcast.assert_awaited_once()
    message = broadcast.await_args.args[0]
    assert message["type"] == "alert"
    assert ServerMessage.model_validate(message).type.value == "alert"

    active = http_client.get("/alerts/active")
    assert active.status_code == 200
    assert [row["alert_id"] for row in active.json()] == ["alert-1"]
    assert http_client.get("/alerts/history").json() == []


def test_ingest_resolved_alert_is_historical(client):
    http_client, _ = client
    response = http_client.post(
        "/alerts",
        json=_alert_message(
            "alert-3", status="resolved", resolved_at="2026-11-20T10:05:00Z"
        ),
    )
    assert response.status_code == 201
    assert http_client.get("/alerts/active").json() == []
    assert [row["alert_id"] for row in http_client.get("/alerts/history").json()] == [
        "alert-3"
    ]


def test_acknowledge_moves_alert_to_history(client):
    http_client, _ = client
    http_client.post("/alerts", json=_alert_message("alert-1"))
    http_client.post("/alerts", json=_alert_message("alert-2"))

    response = http_client.post("/alerts/alert-1/acknowledge")
    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"

    assert {row["alert_id"] for row in http_client.get("/alerts/active").json()} == {
        "alert-2"
    }
    assert {row["alert_id"] for row in http_client.get("/alerts/history").json()} == {
        "alert-1"
    }
    assert http_client.post("/alerts/missing/acknowledge").status_code == 404


def test_ingest_rejects_invalid_alert(client):
    http_client, _ = client
    message = _alert_message()
    message["payload"].pop("title")
    assert http_client.post("/alerts", json=message).status_code == 422


def test_rule_config_crud(client):
    http_client, _ = client
    created = http_client.post(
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

    listed = http_client.get("/rules")
    assert listed.status_code == 200
    assert [row["name"] for row in listed.json()] == ["Entrance"]
    assert [
        row["name"] for row in http_client.get("/rules?camera_id=cam-01").json()
    ] == ["Entrance"]
    assert http_client.get(f"/rules/{config_id}").status_code == 200

    updated = http_client.patch(f"/rules/{config_id}", json={"enabled": False})
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False

    assert http_client.delete(f"/rules/{config_id}").status_code == 204
    assert http_client.get(f"/rules/{config_id}").status_code == 404


def test_rule_config_requires_threshold_for_threshold_rules(client):
    http_client, _ = client
    response = http_client.post(
        "/rules",
        json={"camera_id": "cam-01", "name": "Crowd", "rule_type": "count_threshold"},
    )
    assert response.status_code == 422


def test_rule_config_rejects_rule_without_alert_support(client):
    http_client, _ = client
    response = http_client.post(
        "/rules",
        json={"camera_id": "cam-01", "name": "Crossing", "rule_type": "line_crossing"},
    )
    assert response.status_code == 422


def test_persist_alert_message_is_idempotent(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    monkeypatch.setattr(alert_service, "get_engine", lambda: engine)

    first = alert_service.persist_alert_message(_alert_message())
    second = alert_service.persist_alert_message(_alert_message())

    assert first is not None and second is not None
    assert first.alert_id == second.alert_id == "alert-1"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Alert)) == 1
    engine.dispose()


@pytest.mark.asyncio
async def test_process_redis_message_persists_alert_before_broadcast(monkeypatch):
    monkeypatch.setattr(app_main.settings, "database_url", "sqlite://")
    stored = Alert(
        alert_id="alert-1",
        camera_id="cam-01",
        zone_id="zone-1",
        rule_type="zone_entry",
        event_type="entered_zone",
        severity="warning",
        title="Restricted zone activity",
        description="Track entered the zone.",
        status="active",
        triggered_at=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        track_id=7,
        source="rule_engine",
        alert_metadata={},
    )

    with (
        patch.object(app_main, "persist_alert_message", return_value=stored) as persist,
        patch.object(app_main.manager, "broadcast", new_callable=AsyncMock) as broadcast,
    ):
        await app_main._process_redis_message(_alert_message())

    persist.assert_called_once()
    message = broadcast.await_args.args[0]
    assert message["type"] == "alert"
    assert message["payload"]["alert_id"] == "alert-1"
    assert message["payload"]["status"] == "active"
