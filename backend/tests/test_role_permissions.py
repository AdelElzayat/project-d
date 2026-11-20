from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import _create_access_token, _create_refresh_token
from app.db.base import Base
from app.db.models.user import User
from app.db.session import get_db
from app.main import app
from app.services import worker_agent

ADMIN_ID = "user-admin"
VIEWER_ID = "user-viewer"
OPERATOR_ID = "user-operator"

SHARED_READ_ENDPOINTS = (
    "/cameras",
    "/zones",
    "/lines",
    "/settings",
    "/events",
    "/events/stats",
    "/alerts/active",
    "/alerts/history",
    "/analytics/counts-per-class",
    "/analytics/alerts-per-day",
    "/aggregates",
    "/rules",
    "/status",
)

ADMIN_ONLY_OPERATIONS = (
    ("get", "/users", {}),
    ("get", f"/users/{VIEWER_ID}", {}),
    (
        "post",
        "/users",
        {
            "json": {
                "username": "new-user",
                "email": "new-user@example.com",
                "password": "password123",
                "role": "viewer",
            }
        },
    ),
    ("put", f"/users/{VIEWER_ID}", {"json": {"role": "admin"}}),
    ("delete", f"/users/{VIEWER_ID}", {}),
    ("get", "/retention", {}),
    ("post", "/retention/cleanup", {}),
    ("put", "/settings/theme", {"json": {"value": "dark"}}),
    ("delete", "/settings/theme", {}),
    ("post", "/cameras/cam-01/start", {"json": {"source": "videos/demo.mp4"}}),
    ("post", "/cameras/cam-01/stop", {}),
    ("post", "/alerts/alert-01/acknowledge", {}),
)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    async def no_workers() -> list[dict[str, Any]]:
        return []

    async def no_status_request() -> None:
        return None

    monkeypatch.setattr(worker_agent, "get_worker_status", no_workers)
    monkeypatch.setattr(worker_agent, "request_status", no_status_request)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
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
                User(
                    user_id=OPERATOR_ID,
                    username="operator",
                    email="operator@example.com",
                    password_hash="hashed",
                    role="operator",
                ),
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
        engine.dispose()


def _auth_headers(user_id: str, role: str) -> dict[str, str]:
    token = _create_access_token(user_id, role)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("path", ("/users", "/retention", *SHARED_READ_ENDPOINTS))
def test_protected_endpoint_requires_access_token(client: TestClient, path: str):
    assert client.get(path).status_code == 401


def test_protected_endpoint_rejects_refresh_token(client: TestClient):
    token = _create_refresh_token(ADMIN_ID, "admin")

    response = client.get(
        "/users", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token type"


@pytest.mark.parametrize("path", SHARED_READ_ENDPOINTS)
def test_viewer_can_read_shared_endpoints(client: TestClient, path: str):
    response = client.get(path, headers=_auth_headers(VIEWER_ID, "viewer"))

    assert response.status_code == 200


@pytest.mark.parametrize(("method", "path", "kwargs"), ADMIN_ONLY_OPERATIONS)
def test_viewer_cannot_use_admin_endpoints(
    client: TestClient, method: str, path: str, kwargs: dict[str, Any]
):
    response = getattr(client, method)(
        path, headers=_auth_headers(VIEWER_ID, "viewer"), **kwargs
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role"


def test_admin_can_use_admin_endpoints(client: TestClient):
    headers = _auth_headers(ADMIN_ID, "admin")

    assert client.get("/users", headers=headers).status_code == 200
    assert client.get("/retention", headers=headers).status_code == 200

    created = client.post(
        "/users",
        headers=headers,
        json={
            "username": "new-user",
            "email": "new-user@example.com",
            "password": "password123",
            "role": "viewer",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "viewer"

    assert (
        client.put(
            "/settings/theme", headers=headers, json={"value": "dark"}
        ).status_code
        == 200
    )
    assert client.delete("/settings/theme", headers=headers).status_code == 204


def test_role_is_taken_from_database_not_token_claim(client: TestClient):
    viewer_with_admin_claim = client.get(
        "/users", headers=_auth_headers(VIEWER_ID, "admin")
    )
    admin_with_viewer_claim = client.get(
        "/users", headers=_auth_headers(ADMIN_ID, "viewer")
    )

    assert viewer_with_admin_claim.status_code == 403
    assert admin_with_viewer_claim.status_code == 200


def test_role_update_changes_permissions_for_existing_token(client: TestClient):
    admin_headers = _auth_headers(ADMIN_ID, "admin")
    viewer_headers = _auth_headers(VIEWER_ID, "viewer")

    assert client.get("/users", headers=viewer_headers).status_code == 403

    promoted = client.put(
        f"/users/{VIEWER_ID}", headers=admin_headers, json={"role": "admin"}
    )
    assert promoted.status_code == 200
    assert client.get("/users", headers=viewer_headers).status_code == 200

    demoted = client.put(
        f"/users/{VIEWER_ID}", headers=admin_headers, json={"role": "viewer"}
    )
    assert demoted.status_code == 200
    assert client.get("/users", headers=viewer_headers).status_code == 403


def test_unrecognized_role_is_denied(client: TestClient):
    headers = _auth_headers(OPERATOR_ID, "operator")

    assert client.get("/users", headers=headers).status_code == 403
    assert client.get("/cameras", headers=headers).status_code == 403
