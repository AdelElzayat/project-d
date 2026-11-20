from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services import worker_agent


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


def test_aggregates_require_authentication(unauthenticated_client):
    payload = {
        "camera_id": "cam-01",
        "metric_name": "person_count",
        "bucket_start": "2026-11-20T10:00:00Z",
        "value": 1,
    }
    client = unauthenticated_client
    assert client.post("/aggregates", json=payload).status_code == 401
    assert (
        client.post(
            "/aggregates", json=payload, headers={"Authorization": "Bearer invalid"}
        ).status_code
        == 401
    )


def test_aggregates_accept_authenticated_worker(client):
    http_client, user = client
    user.role = "admin"
    response = http_client.post(
        "/aggregates",
        json={
            "camera_id": "cam-01",
            "metric_name": "person_count",
            "bucket_start": "2026-11-20T10:00:00Z",
            "value": 1,
        },
        headers={"Authorization": "Bearer token"},
    )
    assert response.status_code == 201

    user.role = "viewer"
    response = http_client.post(
        "/aggregates",
        json={
            "camera_id": "cam-01",
            "metric_name": "person_count",
            "bucket_start": "2026-11-20T10:00:00Z",
            "value": 2,
        },
        headers={"Authorization": "Bearer token"},
    )
    assert response.status_code == 403
    user.role = "admin"


def test_start_stop_require_admin_role(client, monkeypatch):
    http_client, user = client
    published = []
    monkeypatch.setattr(worker_agent, "publish_command", _async_publish(published))

    user.role = "viewer"
    assert (
        http_client.post("/cameras/cam-01/stop").status_code == 403
    )
    user.role = "admin"
    assert http_client.post("/cameras/cam-01/stop").status_code == 202
    assert published == [{"action": "stop", "camera_id": "cam-01"}]


def _async_publish(published):
    async def publish(command):
        published.append(command)

    return publish


def test_retention_config_requires_privileged_role(client):
    http_client, user = client
    user.role = "viewer"
    assert http_client.get("/retention").status_code == 403
    assert http_client.post("/retention/cleanup").status_code == 403
