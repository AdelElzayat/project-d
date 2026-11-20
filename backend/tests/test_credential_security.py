import json
import logging
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.config import get_settings
from app.db.base import Base
from app.db.models.camera import Camera
from app.db.security import decrypt_credential
from app.db.session import get_db
from app.main import app


@pytest.fixture
def credential_key(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("CREDENTIAL_KEY", key)
    get_settings.cache_clear()
    yield key
    get_settings.cache_clear()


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
        yield TestClient(app), factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        engine.dispose()


def test_camera_credentials_are_encrypted_at_rest(client, credential_key):
    http_client, factory = client
    secret = "rtsp://user:secret@host/stream"

    response = http_client.post(
        "/cameras",
        data={"name": "Entrance", "credentials": secret},
    )
    assert response.status_code == 201

    with factory() as session:
        stored = session.scalars(select(Camera)).one()
        assert stored.credentials_enc != secret
        assert "secret" not in stored.credentials_enc
        assert decrypt_credential(stored.credentials_enc) == secret


def test_camera_credentials_are_not_returned_or_logged(client, credential_key, caplog):
    http_client, _ = client
    secret = "rtsp://user:secret@host/stream"

    with caplog.at_level(logging.INFO):
        created = http_client.post(
            "/cameras",
            data={"name": "Entrance", "credentials": secret},
        )
        listed = http_client.get("/cameras")
        fetched = http_client.get(f"/cameras/{created.json()['camera_id']}")

    assert created.status_code == 201
    assert listed.status_code == 200
    assert fetched.status_code == 200

    for body in (created.json(), listed.json(), fetched.json()):
        assert "credentials_enc" not in json.dumps(body)
        assert "secret" not in json.dumps(body)
    assert "secret" not in caplog.text


def test_stream_url_credentials_are_masked_without_mutating_storage(client, credential_key):
    http_client, factory = client
    secret_url = "rtsp://user:secret@host/stream"

    created = http_client.post(
        "/cameras",
        data={"name": "Entrance", "stream_url": secret_url},
    )
    assert created.status_code == 201
    camera_id = created.json()["camera_id"]

    listed = http_client.get("/cameras")
    fetched = http_client.get(f"/cameras/{camera_id}")

    assert listed.json()["cameras"][0]["stream_url"] == "rtsp://***:***@host/stream"
    assert fetched.json()["stream_url"] == "rtsp://***:***@host/stream"
    assert "user:secret@" not in json.dumps(listed.json())
    assert "user:secret@" not in json.dumps(fetched.json())

    with factory() as session:
        stored = session.scalars(select(Camera)).one()
        assert stored.stream_url == secret_url
