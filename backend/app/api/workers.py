import asyncio
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.repositories import cameras as camera_repo
from app.services import worker_agent, worker_status

logger = logging.getLogger(__name__)
router = APIRouter()


class StartCameraRequest(BaseModel):
    source: str | None = Field(default=None, max_length=1024)
    options: dict[str, Any] | None = None
    restart: bool = False


async def _publish(command: dict[str, Any]) -> None:
    try:
        await worker_agent.publish_command(command)
    except (RuntimeError, RedisError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def _log_status_request_error(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.debug("worker status request failed: %r", task.exception())


@router.post("/cameras/{camera_id}/start", status_code=status.HTTP_202_ACCEPTED)
async def start_camera(
    camera_id: str,
    db: SessionDep,
    current_user: Admin,
    request: StartCameraRequest | None = None,
):
    data = request or StartCameraRequest()
    source = (data.source or "").strip()
    camera = camera_repo.get_camera(db, camera_id)
    if not source and camera is not None and camera.stream_url:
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
    # Persisted per-camera settings are the baseline; explicit start options win.
    options: dict[str, Any] = {}
    if camera is not None and isinstance(camera.worker_options, dict):
        options.update(camera.worker_options)
    if data.options:
        options.update(data.options)
    if options:
        command["options"] = options
    if data.restart:
        command["restart"] = True
    await _publish(command)
    return {"camera_id": camera_id, "action": "start", "status": "command_sent"}


@router.post("/cameras/{camera_id}/stop", status_code=status.HTTP_202_ACCEPTED)
async def stop_camera(camera_id: str, current_user: Admin):
    await _publish({"action": "stop", "camera_id": camera_id})
    return {"camera_id": camera_id, "action": "stop", "status": "command_sent"}


@router.get("/status")
async def system_status(current_user: AdminOrViewer):
    if not worker_status.get_cached_status(None):
        task = asyncio.create_task(worker_agent.request_status())
        task.add_done_callback(_log_status_request_error)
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
