from fastapi import APIRouter

router = APIRouter()


@router.get("/cameras")
def list_cameras():
    return {"cameras": []}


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
