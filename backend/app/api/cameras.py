from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.camera import Camera
from app.db.session import get_db

router = APIRouter()

SessionDep = Annotated[Session, Depends(get_db)]


@router.get("/cameras")
def list_cameras(db: SessionDep):
    cameras = db.scalars(select(Camera)).all()
    return {
        "cameras": [
            {
                "camera_id": camera.camera_id,
                "name": camera.name,
                "location": camera.location,
                "status": camera.status,
            }
            for camera in cameras
        ]
    }


@router.post("/cameras")
def create_camera():
    return {"message": "camera created (stub)"}


@router.get("/cameras/{camera_id}")
def get_camera(camera_id: str):
    return {"camera_id": camera_id, "name": "stub"}


@router.put("/cameras/{camera_id}")
def update_camera(camera_id: str):
    return {"message": "camera updated (stub)"}


@router.delete("/cameras/{camera_id}")
def delete_camera(camera_id: str):
    return {"message": "camera deleted (stub)"}
