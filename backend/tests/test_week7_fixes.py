"""Regression tests for the Week 7 audit fixes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import _create_access_token
from app.config import DEV_SECRET_KEY, Settings, get_settings
from app.db.base import Base
from app.db.models import Camera, Event, MinuteAggregate, SnapshotPath, User
from app.db.session import get_db
from app.main import app
from app.services import worker_agent
from app.services.aggregation import aggregate_events
from app.services.events import persist_event
from contracts.zone_events import Event as ContractEvent

ADMIN_ID = "admin-1"
VIEWER_ID = "viewer-1"
CAMERA_ID = "cam-1"


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session


@pytest.fixture
def client(engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    async def no_status_request() -> None:
        return None

    monkeypatch.setattr(worker_agent, "request_status", no_status_request)

    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        session.add_all(
            [
                User(
                    user_id=ADMIN_ID,
                    username="admin",
                    email="admin@example.com",
                    password_hash="hashed",
                    role="admin",
                ),
                User(
                    user_id=VIEWER_ID,
                    username="viewer",
                    email="viewer@example.com",
                    password_hash="hashed",
                    role="viewer",
                ),
                Camera(camera_id=CAMERA_ID, user_id=ADMIN_ID, name="Entrance"),
            ]
        )
        session.commit()

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def _auth(user_id: str, role: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_create_access_token(user_id, role)}"}


def _dt(hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(2026, 11, 20, hour, minute, second, tzinfo=timezone.utc)


def _contract_event(event_id: str, **payload_overrides: Any) -> ContractEvent:
    payload: dict[str, Any] = {
        "event_id": event_id,
        "event_type": "entered_zone",
        "metadata": {},
    }
    payload.update(payload_overrides)
    return ContractEvent.model_validate(
        {
            "type": "event",
            "camera_id": CAMERA_ID,
            "timestamp": _dt(10, 0, 5),
            "payload": payload,
        }
    )


def test_production_requires_non_default_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production", secret_key=DEV_SECRET_KEY)
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            _env_file=None,
            environment="production",
            secret_key="REPLACE_WITH_A_LONG_RANDOM_JWT_SECRET",
        )

    valid_credential_key = "M1Lagg36jylQdn1svXAkknciESSBHqZeJLGYQzXt5cI="
    settings = Settings(
        _env_file=None,
        environment="production",
        secret_key="a-long-random-secret",
        credential_key=valid_credential_key,
    )
    assert settings.secret_key == "a-long-random-secret"
    assert settings.credential_key == valid_credential_key


def test_event_list_pagination_is_bounded(client: TestClient) -> None:
    headers = _auth(VIEWER_ID, "viewer")
    assert client.get("/events", headers=headers, params={"limit": 0}).status_code == 422
    assert client.get("/events", headers=headers, params={"limit": 1001}).status_code == 422
    assert client.get("/events", headers=headers, params={"offset": -1}).status_code == 422


def test_snapshot_endpoint_serves_only_files_under_snapshot_root(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot_root = tmp_path / "snapshots"
    (snapshot_root / CAMERA_ID).mkdir(parents=True)
    (snapshot_root / CAMERA_ID / "frame.jpg").write_bytes(b"fake-jpeg")
    monkeypatch.setattr(get_settings(), "snapshot_root", str(snapshot_root))

    db_session.add(Event(event_id="evt-snapshot", camera_id=CAMERA_ID, timestamp=_dt(10, 0), event_type="entered_zone"))
    db_session.add(
        SnapshotPath(
            camera_id=CAMERA_ID,
            event_id="evt-snapshot",
            path=f"{CAMERA_ID}/frame.jpg",
        )
    )
    db_session.commit()

    response = client.get("/events/evt-snapshot/snapshot", headers=_auth(VIEWER_ID, "viewer"))
    assert response.status_code == 200
    assert response.content == b"fake-jpeg"
    assert client.get("/events/evt-snapshot/snapshot").status_code == 401


def test_snapshot_endpoint_rejects_traversal(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "snapshot_root", str(tmp_path))
    db_session.add(
        SnapshotPath(camera_id=CAMERA_ID, event_id="evt-evil", path="../outside.jpg")
    )
    db_session.commit()

    response = client.get("/events/evt-evil/snapshot", headers=_auth(VIEWER_ID, "viewer"))
    assert response.status_code == 404


def test_retried_event_gets_trajectory_and_snapshot(db_session: Session) -> None:
    first = _contract_event("evt-retry")
    stored = persist_event(db_session, first)
    assert stored.trajectory is None

    retry = _contract_event(
        "evt-retry",
        trajectory=[{"x": 1.0, "y": 2.0}],
        metadata={"snapshot_path": f"{CAMERA_ID}/retry.jpg"},
    )
    persist_event(db_session, retry, snapshot_path=f"{CAMERA_ID}/retry.jpg")

    db_session.refresh(stored)
    assert stored.trajectory == [{"x": 1.0, "y": 2.0}]
    rows = db_session.query(SnapshotPath).filter_by(event_id="evt-retry").all()
    assert [row.path for row in rows] == [f"{CAMERA_ID}/retry.jpg"]


def test_worker_options_round_trip_and_start_override(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    published: list[dict[str, Any]] = []

    async def capture(command: dict[str, Any]) -> None:
        published.append(command)

    monkeypatch.setattr(worker_agent, "publish_command", capture)
    headers = _auth(ADMIN_ID, "admin")
    options = {"model_size": "n", "confidence": 0.4, "frame_skip": 2}

    created = client.post(
        "/cameras",
        headers=headers,
        data={"name": "Back Door", "worker_options": json.dumps(options)},
    )
    assert created.status_code == 201
    camera_id = created.json()["camera_id"]
    assert created.json()["worker_options"] == options

    bad = client.post(
        "/cameras",
        headers=headers,
        data={"name": "Bad", "worker_options": '{"model_size": 123}'},
    )
    assert bad.status_code == 400

    started = client.post(
        f"/cameras/{camera_id}/start",
        headers=headers,
        json={"source": "rtsp://example.test/stream", "options": {"confidence": 0.8}},
    )
    assert started.status_code == 202
    assert published[-1]["options"] == {
        "model_size": "n",
        "confidence": 0.8,
        "frame_skip": 2,
    }


def test_last_admin_cannot_be_demoted_or_deleted(client: TestClient) -> None:
    headers = _auth(ADMIN_ID, "admin")

    demote = client.put(f"/users/{ADMIN_ID}", headers=headers, json={"role": "viewer"})
    assert demote.status_code == 400
    assert demote.json()["detail"] == "You cannot demote your own admin account"

    delete = client.delete(f"/users/{ADMIN_ID}", headers=headers)
    assert delete.status_code == 400
    assert delete.json()["detail"] == "You cannot delete your own account"

    # Other admins remain manageable; the self-lockout guard is user-specific.
    assert (
        client.put(f"/users/{VIEWER_ID}", headers=headers, json={"role": "admin"}).status_code
        == 200
    )
    assert (
        client.put(f"/users/{VIEWER_ID}", headers=headers, json={"role": "viewer"}).status_code
        == 200
    )


def test_refresh_rotates_token_and_ignores_unknown_user(client: TestClient) -> None:
    from app.api.auth import _create_refresh_token

    token = _create_refresh_token(ADMIN_ID, "admin")
    response = client.post("/auth/refresh", json={"refresh_token": token})
    assert response.status_code == 200
    assert response.json()["refresh_token"] != token

    unknown = _create_refresh_token("deleted-user", "admin")
    assert client.post("/auth/refresh", json={"refresh_token": unknown}).status_code == 401


def test_aggregation_skips_incomplete_bucket(db_session: Session) -> None:
    db_session.add_all(
        [
            Event(event_id="evt-1", camera_id=CAMERA_ID, timestamp=_dt(10, 0, 10), event_type="entered_zone"),
            Event(event_id="evt-2", camera_id=CAMERA_ID, timestamp=_dt(10, 0, 40), event_type="entered_zone"),
        ]
    )
    db_session.commit()

    assert aggregate_events(db_session, since=_dt(10, 0), until=_dt(10, 0, 30)) == 0
    assert db_session.query(MinuteAggregate).count() == 0

    assert aggregate_events(db_session, since=_dt(10, 0), until=_dt(10, 1)) == 1
    row = db_session.query(MinuteAggregate).one()
    assert row.value == 2


def test_aggregation_stale_cleanup_preserves_worker_metrics(db_session: Session) -> None:
    db_session.add_all(
        [
            Event(event_id="evt-a", camera_id=CAMERA_ID, timestamp=_dt(10, 0, 10), event_type="entered_zone"),
            Event(event_id="evt-b", camera_id=CAMERA_ID, timestamp=_dt(10, 0, 20), event_type="exited_zone"),
        ]
    )
    db_session.commit()

    db_session.add(
        MinuteAggregate(
            camera_id=CAMERA_ID,
            metric_name="worker_custom",
            bucket_start=_dt(10, 0).replace(tzinfo=None),
            value=7,
            granularity="minute",
        )
    )
    db_session.commit()

    assert aggregate_events(db_session, since=_dt(10, 0), until=_dt(10, 1)) == 2
    db_session.delete(db_session.get(Event, "evt-b"))
    db_session.commit()
    aggregate_events(db_session, since=_dt(10, 0), until=_dt(10, 1))

    metrics = {
        row.metric_name: row.value for row in db_session.query(MinuteAggregate).all()
    }
    assert metrics == {"entered_zone": 1, "worker_custom": 7}
