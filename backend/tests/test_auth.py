from unittest.mock import MagicMock

import pytest
from argon2 import PasswordHasher
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.auth import _create_access_token, limiter, require_role
from app.db.models.user import User
from app.db.session import get_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_limiter():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def mock_db():
    db = MagicMock()
    app.dependency_overrides[get_db] = lambda: db
    yield db
    app.dependency_overrides.pop(get_db, None)


def test_login_missing_fields(mock_db):
    response = client.post("/auth/login", json={})
    assert response.status_code == 422


def test_login_user_not_found(mock_db):
    mock_db.scalars.return_value.first.return_value = None

    response = client.post("/auth/login", json={"username": "nobody", "password": "password"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


def test_login_wrong_password(mock_db):
    mock_user = MagicMock(spec=User)
    mock_user.password_hash = PasswordHasher().hash("correct_password")
    mock_db.scalars.return_value.first.return_value = mock_user

    response = client.post("/auth/login", json={"username": "admin", "password": "wrong_password"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


def test_login_is_rate_limited(mock_db):
    mock_db.scalars.return_value.first.return_value = None
    payload = {"username": "nobody", "password": "password"}

    for _ in range(5):
        assert client.post("/auth/login", json=payload).status_code == 401

    response = client.post("/auth/login", json=payload)
    assert response.status_code == 429
    assert "Rate limit exceeded" in response.json()["error"]


def test_refresh_with_invalid_token(mock_db):
    response = client.post("/auth/refresh", json={"refresh_token": "fake_token_123"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired refresh token"


def test_refresh_with_access_token(mock_db):
    access_token = _create_access_token("user123", "admin")

    response = client.post("/auth/refresh", json={"refresh_token": access_token})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token type"


def test_auth_me_no_token(mock_db):
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_auth_me_invalid_token(mock_db):
    response = client.get("/auth/me", headers={"Authorization": "Bearer garbage_token"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired token"


def test_auth_me_user_not_found(mock_db):
    mock_db.get.return_value = None
    token = _create_access_token("deleted_user", "admin")

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json()["detail"] == "User not found"


def test_require_role_insufficient():
    mock_user = MagicMock(spec=User)
    mock_user.role = "viewer"
    role_guard = require_role("admin")

    with pytest.raises(HTTPException) as exc_info:
        role_guard(mock_user)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Insufficient role"