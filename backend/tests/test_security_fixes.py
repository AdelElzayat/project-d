"""Regression tests for the Week 8 security findings W8-004 to W8-006."""

from __future__ import annotations

import asyncio
from concurrent.futures import CancelledError
from contextlib import suppress
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

from app.api.auth import _create_access_token, _create_refresh_token
from app.db.base import Base
from app.db.models.user import User
from app.db.session import get_db
from app.main import app
from app.services import token_revocation, worker_agent
from app.services.stream_tokens import create_stream_token, decode_stream_token

USER_ID = "security-fix-user"


@pytest.fixture(autouse=True)
def clean_revocation():
    token_revocation.reset()
    yield
    token_revocation.reset()


@pytest.fixture
def client():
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
                user_id=USER_ID,
                username="security-tester",
                email="security@example.com",
                password_hash="hashed",
                role="admin",
            )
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
        engine.dispose()


def test_logout_revokes_access_token_for_rest(client):
    token = _create_access_token(USER_ID, "admin")
    assert (
        client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 200
    )

    assert (
        client.post(
            "/auth/logout", headers={"Authorization": f"Bearer {token}"}
        ).status_code
        == 204
    )
    response = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has been revoked"


def test_logout_revokes_refresh_token(client):
    access = _create_access_token(USER_ID, "admin")
    refresh = _create_refresh_token(USER_ID, "admin")

    client.post("/auth/logout", headers={"Authorization": f"Bearer {access}"})

    response = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has been revoked"


def test_logout_revokes_websocket_token(client):
    token = _create_access_token(USER_ID, "admin")
    with suppress(CancelledError, asyncio.CancelledError), client.websocket_connect(
        f"/ws?token={token}"
    ):
        pass

    client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})

    with pytest.raises(WebSocketDisconnect) as exc, client.websocket_connect(
        f"/ws?token={token}"
    ):
        pass
    assert exc.value.code == 4401


def test_logout_is_idempotent_for_invalid_token(client):
    response = client.post(
        "/auth/logout", headers={"Authorization": "Bearer not-a-token"}
    )
    assert response.status_code == 204


def test_issue_stream_token_is_camera_scoped_and_short_lived(client):
    token = _create_access_token(USER_ID, "admin")

    response = client.get(
        "/stream/cam-01/token", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "stream"
    assert 0 < body["expires_in"] <= 300
    payload = decode_stream_token(body["token"])
    assert payload is not None
    assert payload["cam"] == "cam-01"
    assert payload["sub"] == USER_ID


def test_stream_rejects_access_token_in_query_string(client, monkeypatch):
    monkeypatch.setattr(
        worker_agent, "get_stream_url", AsyncMock(return_value=None)
    )
    access = _create_access_token(USER_ID, "admin")

    response = client.get("/stream/cam-01", params={"token": access})

    assert response.status_code == 401
    assert "stream token" in response.json()["detail"]


def test_stream_token_is_rejected_for_another_camera(client, monkeypatch):
    monkeypatch.setattr(
        worker_agent, "get_stream_url", AsyncMock(return_value=None)
    )
    stream_token, _ = create_stream_token(USER_ID, "cam-01")

    response = client.get("/stream/cam-02", params={"token": stream_token})

    assert response.status_code == 403


def test_stream_token_accepts_header_authentication(client, monkeypatch):
    monkeypatch.setattr(
        worker_agent, "get_stream_url", AsyncMock(return_value=None)
    )
    access = _create_access_token(USER_ID, "admin")

    response = client.get(
        "/stream/cam-01", headers={"Authorization": f"Bearer {access}"}
    )

    assert response.status_code == 404


def test_logout_revokes_stream_token(client):
    stream_token, _ = create_stream_token(USER_ID, "cam-01")
    access = _create_access_token(USER_ID, "admin")

    client.post("/auth/logout", headers={"Authorization": f"Bearer {access}"})

    assert decode_stream_token(stream_token) is None


def test_config_rejects_placeholder_secrets_outside_development():
    from app.config import Settings

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            environment="staging",
            secret_key="REPLACE_WITH_A_LONG_RANDOM_JWT_SECRET",
            credential_key="REPLACE_WITH_A_GENERATED_FERNET_KEY",
            seed_admin_password="REPLACE_WITH_A_STRONG_ADMIN_PASSWORD",
        )
