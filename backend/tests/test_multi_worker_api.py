from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.db.base import Base
from app.db.models.camera import Camera
from app.db.models.event import Event
from app.db.models.line import Line
from app.db.models.zone import Zone
from app.db.session import get_db
from app.main import app
from app.services import worker_agent, worker_status


@pytest.fixture
def db_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add_all(
            [
                Camera(
                    camera_id="cam-01",
                    user_id="user-1",
                    name="Front",
                    stream_url="rtsp://front",
                    worker_options={"frame_skip": 2},
                ),
                Camera(
                    camera_id="cam-02",
                    user_id="user-1",
                    name="Back",
                    stream_url="rtsp://back",
                ),
                Zone(zone_id="zone-01", camera_id="cam-01", name="Entry"),
                Zone(zone_id="zone-02", camera_id="cam-02", name="Yard"),
                Line(line_id="line-01", camera_id="cam-01", name="Gate"),
                Line(line_id="line-02", camera_id="cam-02", name="Lane"),
                Event(
                    event_id="event-01",
                    camera_id="cam-01",
                    event_type="zone_entry",
                    timestamp=datetime(2026, 11, 21, tzinfo=timezone.utc),
                ),
                Event(
                    event_id="event-02",
                    camera_id="cam-02",
                    event_type="zone_exit",
                    timestamp=datetime(2026, 11, 21, tzinfo=timezone.utc),
                ),
            ]
        )
        db.commit()
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def client(db_factory):
    def override_get_db():
        with db_factory() as session:
            yield session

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
        worker_status.clear_status_cache()


def test_start_workers_publishes_one_command_per_camera(client, monkeypatch):
    publish = AsyncMock()
    monkeypatch.setattr(worker_agent, "publish_command", publish)

    response = client.post(
        "/workers/start",
        json={
            "cameras": [
                {"camera_id": "cam-01", "options": {"confidence": 0.7}},
                {"camera_id": "cam-02", "source": "videos/demo.mp4"},
            ]
        },
        headers={"Authorization": "Bearer token"},
    )

    assert response.status_code == 202
    assert response.json() == {
        "results": [
            {"camera_id": "cam-01", "action": "start", "status": "command_sent"},
            {"camera_id": "cam-02", "action": "start", "status": "command_sent"},
        ]
    }
    assert [call.args[0] for call in publish.await_args_list] == [
        {
            "action": "start",
            "camera_id": "cam-01",
            "source": "rtsp://front",
            "options": {"frame_skip": 2, "confidence": 0.7},
        },
        {
            "action": "start",
            "camera_id": "cam-02",
            "source": "videos/demo.mp4",
        },
    ]


def test_stop_workers_publishes_one_command_per_camera(client, monkeypatch):
    publish = AsyncMock()
    monkeypatch.setattr(worker_agent, "publish_command", publish)

    response = client.post(
        "/workers/stop",
        json={"camera_ids": ["cam-01", "cam-02"]},
        headers={"Authorization": "Bearer token"},
    )

    assert response.status_code == 202
    assert [call.args[0] for call in publish.await_args_list] == [
        {"action": "stop", "camera_id": "cam-01"},
        {"action": "stop", "camera_id": "cam-02"},
    ]


def test_start_workers_requires_source_for_unknown_camera(client, monkeypatch):
    publish = AsyncMock()
    monkeypatch.setattr(worker_agent, "publish_command", publish)

    response = client.post(
        "/workers/start",
        json={"cameras": [{"camera_id": "missing"}]},
        headers={"Authorization": "Bearer token"},
    )

    assert response.status_code == 400
    publish.assert_not_awaited()


def test_status_filters_workers_by_camera(client, monkeypatch):
    async def fake_worker_status():
        return [
            {"camera_id": "cam-01", "status": "online", "fps": 10.0, "last_frame_at": "a"},
            {"camera_id": "cam-02", "status": "offline", "fps": None, "last_frame_at": None},
        ]

    monkeypatch.setattr(worker_agent, "get_worker_status", fake_worker_status)

    response = client.get(
        "/status?camera_id=cam-02", headers={"Authorization": "Bearer token"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["worker_count"] == 1
    assert data["online_workers"] == 0
    assert data["fps"] == 0
    assert data["workers"][0]["camera_id"] == "cam-02"


def test_camera_filters_apply_to_camera_scoped_lists(client):
    assert [
        camera["camera_id"]
        for camera in client.get(
            "/cameras?camera_id=cam-01", headers={"Authorization": "Bearer token"}
        ).json()["cameras"]
    ] == ["cam-01"]
    assert [
        zone["zone_id"]
        for zone in client.get(
            "/zones?camera_id=cam-01", headers={"Authorization": "Bearer token"}
        ).json()["zones"]
    ] == ["zone-01"]
    assert [
        line["line_id"]
        for line in client.get(
            "/lines?camera_id=cam-01", headers={"Authorization": "Bearer token"}
        ).json()["lines"]
    ] == ["line-01"]

    stats = client.get(
        "/events/stats?camera_id=cam-01", headers={"Authorization": "Bearer token"}
    ).json()
    assert stats == {
        "total": 1,
        "by_type": {"zone_entry": 1},
        "by_camera": {"cam-01": 1},
    }
