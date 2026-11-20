from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.config import get_settings
from app.db.base import Base
from app.db.models import Event
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(monkeypatch):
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


def test_retention_cleanup_requires_snapshot_root(client, monkeypatch):
    http_client, _ = client
    settings = get_settings()
    monkeypatch.setattr(settings, "snapshot_root", None)
    monkeypatch.setattr("app.api.retention.get_settings", lambda: settings)

    response = http_client.post("/retention/cleanup")
    assert response.status_code == 400
    assert "SNAPSHOT_ROOT" in response.json()["detail"]


def test_retention_cleanup_runs_with_configured_root(client, monkeypatch, tmp_path):
    http_client, factory = client
    settings = get_settings()
    monkeypatch.setattr(settings, "snapshot_root", str(tmp_path))
    monkeypatch.setattr("app.api.retention.get_settings", lambda: settings)

    with factory() as session:
        session.add(
            Event(
                event_id="old",
                camera_id="cam-1",
                event_type="entered_zone",
                timestamp=datetime(2026, 10, 1, tzinfo=timezone.utc),
            )
        )
        session.commit()

    response = http_client.post("/retention/cleanup")
    assert response.status_code == 200
    body = response.json()
    assert body["events_deleted"] == 1
    assert body["snapshots_deleted"] == 0

    with factory() as session:
        assert session.scalars(select(Event)).all() == []
