import os
import secrets

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import INSECURE_ADMIN_PASSWORDS
from app.db.models.camera import Camera
from app.db.models.role import Role
from app.db.models.user import User
from app.db.models.zone import Zone
from app.db.security import encrypt_credential
from app.db.session import get_engine

DEFAULT_ROLES = (
    ("admin", "Full access to all resources"),
    ("operator", "Can manage cameras and zones"),
    ("viewer", "Read-only access"),
)


def seed() -> None:
    environment = os.getenv("ENVIRONMENT", "development")
    configured_password = os.getenv("SEED_ADMIN_PASSWORD") or None
    if (
        environment in {"staging", "production"}
        and configured_password in INSECURE_ADMIN_PASSWORDS
    ):
        raise RuntimeError(
            "SEED_ADMIN_PASSWORD must be overridden outside development"
        )

    # Development no longer ships a fixed admin password. A random one is
    # generated on first seed and printed once for the operator.
    generated_password = configured_password is None
    admin_password = configured_password or secrets.token_urlsafe(24)
    engine = get_engine()
    with Session(engine) as session:
        for name, description in DEFAULT_ROLES:
            if session.get(Role, name) is None:
                session.add(Role(name=name, description=description))
        session.flush()
        admin = session.scalar(select(User).where(User.username == "admin"))
        if admin is None:
            admin = User(
                username="admin",
                email="admin@example.com",
                password_hash=PasswordHasher().hash(admin_password),
                role="admin",
            )
            session.add(admin)
            session.flush()
            if generated_password:
                print(
                    "Generated admin password for local development: "
                    f"{admin_password}"
                )
        camera = session.scalar(
            select(Camera).where(
                Camera.user_id == admin.user_id, Camera.name == "Entrance"
            )
        )
        if camera is None:
            camera = Camera(
                user_id=admin.user_id,
                name="Entrance",
                location="Main entrance",
                stream_url="rtsp://example.local/entrance",
                credentials_enc=encrypt_credential("admin:change-me"),
                status="offline",
            )
            session.add(camera)
            session.flush()
        zone = session.scalar(
            select(Zone).where(
                Zone.camera_id == camera.camera_id, Zone.name == "Entrance East"
            )
        )
        if zone is None:
            session.add(
                Zone(
                    camera_id=camera.camera_id,
                    name="Entrance East",
                    geometry={
                        "type": "polygon",
                        "points": [[10, 10], [500, 10], [500, 400], [10, 400]],
                    },
                    rule_type="zone_entry",
                    enabled=True,
                    cooldown_ms=5000,
                )
            )
        session.commit()


if __name__ == "__main__":
    seed()
