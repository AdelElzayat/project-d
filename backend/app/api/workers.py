from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.api.auth import AdminOrOperator, CurrentUser, SessionDep
from app.repositories import cameras as camera_repo
from app.services import worker_agent

router = APIRouter()


class StartCameraRequest(BaseModel):
    source: str | None = Field(default=None, max_length=1024)
    options: dict[str, Any] | None = None
    restart: bool = False


async def _publish(command: dict[str, Any]) -> None:
    try:
        await worker_agent.publish_command(command)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/cameras/{camera_id}/start", status_code=status.HTTP_202_ACCEPTED)
async def start_camera(
    camera_id: str,
    db: SessionDep,
    current_user: AdminOrOperator,
    request: StartCameraRequest | None = None,
):
    data = request or StartCameraRequest()
    source = (data.source or "").strip()
    if not source:
        camera = camera_repo.get_camera(db, camera_id)
        if camera is not None and camera.stream_url:
            source = camera.stream_url
    if not source:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source is required to start a camera",
        )

    command: dict[str, Any] = {
        "action": "start",
        "camera_id": camera_id,
        "source": source,
    }
    if data.options:
        command["options"] = data.options
    if data.restart:
        command["restart"] = True
    await _publish(command)
    return {"camera_id": camera_id, "action": "start", "status": "command_sent"}


@router.post("/cameras/{camera_id}/stop", status_code=status.HTTP_202_ACCEPTED)
async def stop_camera(camera_id: str, current_user: AdminOrOperator):
    await _publish({"action": "stop", "camera_id": camera_id})
    return {"camera_id": camera_id, "action": "stop", "status": "command_sent"}


@router.get("/status")
async def system_status(current_user: CurrentUser):
    workers = await worker_agent.get_worker_status()
    fps = [
        worker["fps"]
        for worker in workers
        if isinstance(worker["fps"], (int, float))
    ]
    frame_times = [
        worker["last_frame_at"] for worker in workers if worker["last_frame_at"]
    ]
    return {
        "workers": workers,
        "worker_count": len(workers),
        "online_workers": sum(1 for worker in workers if worker["status"] == "online"),
        "fps": sum(fps),
        "last_frame_at": max(frame_times) if frame_times else None,
    }
