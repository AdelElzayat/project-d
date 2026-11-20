from __future__ import annotations

from typing import Any

_TELEMETRY_FIELDS = (
    "fps",
    "frame_latency_ms",
    "queue_delay_ms",
    "dropped_frames",
    "mjpeg_url",
    "pid",
    "port",
)

_camera_status: dict[str, dict[str, Any]] = {}


def ingest_status_message(message: dict) -> None:
    """Cache the latest per-camera telemetry from a worker status message."""
    if not isinstance(message, dict):
        return
    status = message.get("status")
    if status == "running_cameras":
        cameras = message.get("cameras")
        if not isinstance(cameras, list):
            return
        latest: dict[str, dict[str, Any]] = {}
        for camera in cameras:
            if not isinstance(camera, dict):
                continue
            camera_id = camera.get("camera_id")
            if not camera_id:
                continue
            camera_id = str(camera_id)
            entry: dict[str, Any] = {
                "camera_id": camera_id,
                **{field: camera.get(field) for field in _TELEMETRY_FIELDS},
            }
            timestamp = camera.get("timestamp", message.get("timestamp"))
            if timestamp is not None:
                entry["timestamp"] = timestamp
            latest[camera_id] = entry
        _camera_status.clear()
        _camera_status.update(latest)
    elif status in {"stopped", "exited"} and message.get("camera_id"):
        _camera_status.pop(str(message["camera_id"]), None)


def get_cached_status(camera_id: str | None) -> dict | list:
    """Return cached telemetry for one camera, or for every camera when no id is given."""
    if camera_id is None:
        return [dict(entry) for entry in _camera_status.values()]
    return dict(_camera_status.get(camera_id, {}))


def clear_status_cache() -> None:
    """Drop all cached telemetry (primarily for tests)."""
    _camera_status.clear()
