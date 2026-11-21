from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.camera import Camera


def get_camera(db: Session, camera_id: str) -> Camera | None:
    return db.get(Camera, camera_id)


def list_cameras(
    db: Session, skip: int = 0, limit: int = 100, camera_id: str | None = None
) -> list[Camera]:
    query = select(Camera)
    if camera_id:
        query = query.where(Camera.camera_id == camera_id)
    return db.scalars(query.offset(skip).limit(limit)).all()


def create_camera(db: Session, camera_data: dict[str, Any]) -> Camera:
    camera = Camera(**camera_data)
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera


def update_camera(
    db: Session, camera_id: str, camera_data: dict[str, Any]
) -> Camera | None:
    camera = db.get(Camera, camera_id)
    if camera is None:
        return None
    for key, value in camera_data.items():
        setattr(camera, key, value)
    db.commit()
    db.refresh(camera)
    return camera


def delete_camera(db: Session, camera_id: str) -> bool:
    camera = db.get(Camera, camera_id)
    if camera is None:
        return False
    reference_image = camera.reference_image
    db.delete(camera)
    db.commit()
    if reference_image:
        path = Path(reference_image)
        if path.exists():
            path.unlink()
    return True
