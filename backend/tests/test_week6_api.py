import asyncio
from concurrent.futures import CancelledError
from contextlib import suppress
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

from app.api.auth import _create_access_token, _create_refresh_token, get_current_user
from app.db.base import Base
from app.db.models.user import User
from app.db.session import get_db
from app.main import app
from app.services import worker_agent
from app.services.stream_tokens import create_stream_token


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

    with factory() as session:
        session.add(
            User(
                user_id="user-1",
                username="tester",
                email="tester@example.com",
                password_hash="hashed",
                role="admin",
            )
        )
        session.commit()

    user = MagicMock()
    user.user_id = "user-1"
    user.role = "admin"

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        engine.dispose()


def test_start_and_stop_publish_worker_commands(client, monkeypatch):
    publish = AsyncMock()
    monkeypatch.setattr(worker_agent, "publish_command", publish)

    start = client.post(
        "/cameras/cam-01/start",
        json={"source": "videos/demo.mp4", "options": {"max_frames": 0}},
        headers={"Authorization": "Bearer token"},
    )
    assert start.status_code == 202
    assert publish.await_args.args[0] == {
        "action": "start",
        "camera_id": "cam-01",
        "source": "videos/demo.mp4",
        "options": {"max_frames": 0},
    }

    stop = client.post(
        "/cameras/cam-01/stop", headers={"Authorization": "Bearer token"}
    )
    assert stop.status_code == 202
    assert publish.await_args.args[0] == {"action": "stop", "camera_id": "cam-01"}


def test_start_requires_source(client):
    response = client.post(
        "/cameras/cam-01/start",
        json={},
        headers={"Authorization": "Bearer token"},
    )
    assert response.status_code == 400


def test_system_status_reports_workers_fps_and_last_frame(client, monkeypatch):
    workers = [
        {
            "camera_id": "cam-01",
            "status": "online",
            "fps": 12.5,
            "last_frame_at": "2026-11-20T10:00:02Z",
            "mjpeg_url": "http://127.0.0.1:8765/stream.mjpg",
        }
    ]

    async def fake_worker_status():
        return workers

    monkeypatch.setattr(worker_agent, "get_worker_status", fake_worker_status)

    response = client.get("/status", headers={"Authorization": "Bearer token"})
    assert response.status_code == 200
    data = response.json()
    assert data["worker_count"] == 1
    assert data["online_workers"] == 1
    assert data["fps"] == 12.5
    assert data["last_frame_at"] == "2026-11-20T10:00:02Z"
    assert data["workers"] == workers


def test_ingest_aggregate_creates_and_updates(client):
    payload = {
        "camera_id": "cam-01",
        "metric_name": "person_count",
        "bucket_start": "2026-11-20T10:00:00Z",
        "value": 3,
    }
    first = client.post("/aggregates", json=payload)
    assert first.status_code == 201
    assert first.json()["value"] == 3

    second = client.post("/aggregates", json={**payload, "value": 5})
    assert second.status_code == 201
    assert second.json()["value"] == 5
    assert second.json()["aggregate_id"] == first.json()["aggregate_id"]

    listed = client.get("/aggregates")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_stream_requires_token(client):
    response = client.get("/stream/cam-01")
    assert response.status_code == 401


def test_stream_returns_404_when_worker_has_no_stream(client, monkeypatch):
    async def no_stream(camera_id):
        return None

    monkeypatch.setattr(worker_agent, "get_stream_url", no_stream)
    stream_token, _ = create_stream_token("user-1", "cam-01")

    response = client.get("/stream/cam-01", params={"token": stream_token})
    assert response.status_code == 404


def test_websocket_rejects_connection_without_token(unauthenticated_client):
    with pytest.raises(WebSocketDisconnect) as exc, unauthenticated_client.websocket_connect("/ws"):
        pass
    assert exc.value.code == 4401


def _authed_ws_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        session.add(
            User(
                user_id="user-1",
                username="tester",
                email="tester@example.com",
                password_hash="hashed",
                role="admin",
            )
        )
        session.commit()

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), lambda: (
        app.dependency_overrides.pop(get_db, None),
        engine.dispose(),
    )


def test_websocket_accepts_valid_access_token():
    client, cleanup = _authed_ws_client()
    token = _create_access_token("user-1", "admin")
    accepted = False
    try:
        with suppress(CancelledError, asyncio.CancelledError), client.websocket_connect(
            f"/ws?token={token}"
        ):
            accepted = True
    finally:
        cleanup()
    assert accepted


def test_websocket_rejects_invalid_token(unauthenticated_client):
    with pytest.raises(WebSocketDisconnect) as exc, unauthenticated_client.websocket_connect("/ws?token=not-a-token"):
        pass
    assert exc.value.code == 4401


def test_websocket_rejects_unknown_user():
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
    client = TestClient(app)
    token = _create_access_token("missing-user", "admin")
    try:
        with pytest.raises(WebSocketDisconnect) as exc, client.websocket_connect(
            f"/ws?token={token}"
        ):
            pass
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
    assert exc.value.code == 4401


def test_websocket_rejects_refresh_token(unauthenticated_client):
    token = _create_refresh_token("user-1", "admin")
    with pytest.raises(WebSocketDisconnect) as exc, unauthenticated_client.websocket_connect(f"/ws?token={token}"):
        pass
    assert exc.value.code == 4401
