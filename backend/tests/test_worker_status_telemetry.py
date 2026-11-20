import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as app_main
from app.api.auth import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services import worker_agent, worker_status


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
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        engine.dispose()


def test_worker_status_cache_roundtrip():
    worker_status.clear_status_cache()
    worker_status.ingest_status_message(
        {
            "status": "running_cameras",
            "timestamp": "2026-11-20T10:00:00Z",
            "cameras": [
                {
                    "camera_id": "cam-01",
                    "fps": 12.5,
                    "frame_latency_ms": 40.0,
                    "queue_delay_ms": 30.0,
                    "dropped_frames": 2,
                    "mjpeg_url": "http://127.0.0.1:8765/stream.mjpg",
                    "pid": 1234,
                    "port": 8765,
                }
            ],
        }
    )

    assert worker_status.get_cached_status("cam-01") == {
        "camera_id": "cam-01",
        "fps": 12.5,
        "frame_latency_ms": 40.0,
        "queue_delay_ms": 30.0,
        "dropped_frames": 2,
        "mjpeg_url": "http://127.0.0.1:8765/stream.mjpg",
        "pid": 1234,
        "port": 8765,
        "timestamp": "2026-11-20T10:00:00Z",
    }
    assert len(worker_status.get_cached_status(None)) == 1
    worker_status.clear_status_cache()
    assert worker_status.get_cached_status(None) == []


def test_get_worker_status_merges_cached_telemetry(monkeypatch):
    worker_status.clear_status_cache()
    worker_status.ingest_status_message(
        {
            "status": "running_cameras",
            "cameras": [
                {
                    "camera_id": "cam-01",
                    "fps": 12.5,
                    "frame_latency_ms": 40.0,
                    "queue_delay_ms": 30.0,
                    "dropped_frames": 2,
                }
            ],
        }
    )

    async def fake_get(key):
        if key == "worker:heartbeat:cam-01":
            return (
                '{"status":"ok","timestamp":"2026-11-20T10:00:02Z",'
                '"payload":{"fps":9.0,"last_frame_at":"2026-11-20T10:00:02Z","mjpeg_url":"http://127.0.0.1:8765/stream.mjpg"}}'
            )
        return None

    async def fake_scan_iter(match):
        if match == "worker:heartbeat:*":
            for key in ["worker:heartbeat:cam-01"]:
                yield key
            return
        if match == "worker:running:*":
            if False:
                yield "worker:running:cam-01"
            return

    fake_client = MagicMock()
    fake_client.get = AsyncMock(side_effect=fake_get)
    fake_client.scan_iter = fake_scan_iter
    fake_client.aclose = AsyncMock()
    monkeypatch.setattr(worker_agent, "_client", lambda: fake_client)

    workers = asyncio.run(worker_agent.get_worker_status())

    assert len(workers) == 1
    assert workers[0]["camera_id"] == "cam-01"
    assert workers[0]["fps"] == 12.5
    assert workers[0]["frame_latency_ms"] == 40.0
    assert workers[0]["queue_delay_ms"] == 30.0
    assert workers[0]["dropped_frames"] == 2
    worker_status.clear_status_cache()


def test_status_endpoint_requests_status_when_cache_empty(client, monkeypatch):
    worker_status.clear_status_cache()
    requested = AsyncMock()
    monkeypatch.setattr(worker_agent, "request_status", requested)

    async def fake_worker_status():
        return []

    monkeypatch.setattr(worker_agent, "get_worker_status", fake_worker_status)

    response = client.get("/status")

    assert response.status_code == 200
    requested.assert_awaited_once()
    worker_status.clear_status_cache()


def test_lifespan_starts_status_subscriber_and_periodic_requester(monkeypatch):
    worker_status.clear_status_cache()
    subscribers = []

    class FakeSubscriber:
        def __init__(self, redis_url=None, channel="camera:stream"):
            self.channel = channel
            self.queue = asyncio.Queue()
            self.stopped = False
            subscribers.append(self)

        async def start(self):
            return None

        async def stop(self):
            self.stopped = True

    monkeypatch.setattr(app_main, "RedisSubscriber", FakeSubscriber)
    monkeypatch.setattr(worker_agent, "request_status", AsyncMock())

    async def exercise():
        async with app_main.lifespan(FastAPI()):
            assert [item.channel for item in subscribers] == [
                "camera:stream",
                "worker:status",
            ]
            status_subscriber = subscribers[1]
            status_subscriber.queue.put_nowait(
                {
                    "status": "running_cameras",
                    "cameras": [{"camera_id": "cam-01", "fps": 5}],
                }
            )
            await asyncio.sleep(0)
            assert worker_status.get_cached_status("cam-01")["fps"] == 5
        assert all(item.stopped for item in subscribers)
        remaining = [
            task
            for task in asyncio.all_tasks()
            if getattr(task.get_coro(), "__name__", "") == "_request_worker_status_periodically"
        ]
        assert all(task.done() or task.cancelled() for task in remaining)

    asyncio.run(exercise())
    worker_status.clear_status_cache()


def test_publish_maps_redis_error_to_503(client, monkeypatch):
    from redis.exceptions import RedisError

    async def failing_publish(command):
        raise RedisError("redis down")

    monkeypatch.setattr(worker_agent, "publish_command", failing_publish)

    response = client.post(
        "/cameras/cam-01/stop", headers={"Authorization": "Bearer token"}
    )
    assert response.status_code == 503
