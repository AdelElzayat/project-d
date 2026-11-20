import shutil
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse
from starlette.datastructures import UploadFile

from app.api.auth import AdminOrOperator, CurrentUser, SessionDep
from app.db.models.camera import Camera
from app.db.security import encrypt_credential
from app.repositories import cameras as camera_repo

router = APIRouter()

REFERENCE_IMAGE_DIR = (
    Path(__file__).resolve().parents[2] / "static" / "reference_images"
)
ALLOWED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
ALLOWED_STATUSES = {"online", "offline"}


def _mask_stream_url(stream_url: str | None) -> str | None:
    """Mask userinfo in a stream URL without changing the stored value."""
    if not stream_url:
        return stream_url
    try:
        parts = urlsplit(stream_url)
    except ValueError:
        return stream_url
    if not parts.netloc or "@" not in parts.netloc:
        return stream_url
    _, host = parts.netloc.rsplit("@", 1)
    return urlunsplit(
        (parts.scheme, f"***:***@{host}", parts.path, parts.query, parts.fragment)
    )


def _camera_out(camera: Camera) -> dict:
    return {
        "camera_id": camera.camera_id,
        "user_id": camera.user_id,
        "name": camera.name,
        "location": camera.location,
        "stream_url": _mask_stream_url(camera.stream_url),
        "reference_image": camera.reference_image,
        "status": camera.status,
        "created_at": camera.created_at.isoformat() if camera.created_at else None,
        "updated_at": camera.updated_at.isoformat() if camera.updated_at else None,
    }


def _form_field(form, name: str) -> str | None:
    value = form.get(name)
    if value is None or value == "":
        return None
    return str(value)


def _form_status(form) -> str | None:
    value = _form_field(form, "status")
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized not in ALLOWED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="status must be 'online' or 'offline'",
        )
    return normalized


def _reference_suffix(upload: UploadFile) -> str:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported reference image type",
        )
    return suffix


def _store_reference_image(
    camera: Camera, upload: UploadFile, suffix: str
) -> None:
    REFERENCE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    file_path = REFERENCE_IMAGE_DIR / f"{camera.camera_id}{suffix}"
    previous = Path(camera.reference_image) if camera.reference_image else None
    with file_path.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    if (
        previous is not None
        and previous != file_path
        and previous.parent == REFERENCE_IMAGE_DIR
        and previous.exists()
    ):
        previous.unlink()
    camera.reference_image = str(file_path)


@router.get("/cameras")
def list_cameras(db: SessionDep, current_user: CurrentUser):
    cameras = camera_repo.list_cameras(db)
    return {"cameras": [_camera_out(camera) for camera in cameras]}


@router.post("/cameras", status_code=status.HTTP_201_CREATED)
async def create_camera(request: Request, db: SessionDep, current_user: AdminOrOperator):
    form = await request.form()
    name = _form_field(form, "name")
    if name is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name is required")
    location = _form_field(form, "location")
    stream_url = _form_field(form, "stream_url")
    credentials = _form_field(form, "credentials")
    camera_status = _form_status(form)
    reference_image = form.get("reference_image")
    suffix = (
        _reference_suffix(reference_image)
        if isinstance(reference_image, UploadFile)
        else None
    )

    camera_data = {
        "user_id": current_user.user_id,
        "name": name,
        "location": location,
        "stream_url": stream_url,
        "credentials_enc": encrypt_credential(credentials) if credentials else None,
    }
    if camera_status is not None:
        camera_data["status"] = camera_status
    camera = camera_repo.create_camera(db, camera_data)
    if isinstance(reference_image, UploadFile) and suffix is not None:
        _store_reference_image(camera, reference_image, suffix)
        db.commit()
        db.refresh(camera)
    return _camera_out(camera)


@router.get("/cameras/{camera_id}")
def get_camera(camera_id: str, db: SessionDep, current_user: CurrentUser):
    camera = camera_repo.get_camera(db, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return _camera_out(camera)


@router.put("/cameras/{camera_id}")
async def update_camera(request: Request, camera_id: str, db: SessionDep, current_user: AdminOrOperator):
    form = await request.form()
    camera = camera_repo.get_camera(db, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    name = _form_field(form, "name")
    location = _form_field(form, "location")
    stream_url = _form_field(form, "stream_url")
    credentials = _form_field(form, "credentials")
    camera_status = _form_status(form)
    reference_image = form.get("reference_image")
    suffix = (
        _reference_suffix(reference_image)
        if isinstance(reference_image, UploadFile)
        else None
    )
    if name is not None:
        camera.name = name
    if location is not None:
        camera.location = location
    if stream_url is not None:
        camera.stream_url = stream_url
    if credentials is not None:
        camera.credentials_enc = encrypt_credential(credentials)
    if camera_status is not None:
        camera.status = camera_status
    if isinstance(reference_image, UploadFile) and suffix is not None:
        _store_reference_image(camera, reference_image, suffix)
    db.commit()
    db.refresh(camera)
    return _camera_out(camera)


@router.delete("/cameras/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(camera_id: str, db: SessionDep, current_user: AdminOrOperator):
    deleted = camera_repo.delete_camera(db, camera_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")


@router.get("/cameras/{camera_id}/reference-image")
def get_reference_image(camera_id: str, db: SessionDep, current_user: CurrentUser):
    camera = camera_repo.get_camera(db, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    if not camera.reference_image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reference image not found")
    image_path = Path(camera.reference_image)
    if not image_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reference image not found")
    return FileResponse(image_path)
