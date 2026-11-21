from __future__ import annotations

import json
import logging
import re
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings
from app.services import worker_status

COMMAND_CHANNEL = "worker:commands"
HEARTBEAT_PREFIX = "worker:heartbeat:"
REGISTRY_PREFIX = "worker:running:"
_SANITIZE_PATTERN = re.compile(r"[^A-Za-z0-9_.-]+")
logger = logging.getLogger(__name__)


def _client() -> Redis | None:
    redis_url = get_settings().redis_url
    if not redis_url:
        return None
    return Redis.from_url(redis_url, encoding="utf-8", decode_responses=True)


def _decode(raw: Any) -> dict[str, Any]:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str):
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _sanitized_camera_id(camera_id: str) -> str:
    """Mirror the worker's registry key sanitization for camera ids."""
    return _SANITIZE_PATTERN.sub("_", camera_id).strip("._") or "camera"


def _registry_owner(camera_id: str, owners: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return owners.get(camera_id) or owners.get(_sanitized_camera_id(camera_id), {})


def _first_present(*values: Any) -> Any:
    return next((value for value in values if value is not None), None)


async def publish_command(command: dict[str, Any]) -> None:
    client = _client()
    if client is None:
        raise RuntimeError("Redis is not configured")
    try:
        await client.publish(COMMAND_CHANNEL, json.dumps(command))
    finally:
        await client.aclose()


async def request_status() -> None:
    """Ask the worker supervisor to publish its current camera status."""
    await publish_command({"action": "status"})


async def get_stream_url(camera_id: str) -> str | None:
    client = _client()
    if client is None:
        return None
    registry_keys = [f"{REGISTRY_PREFIX}{camera_id}"]
    sanitized = _sanitized_camera_id(camera_id)
    if sanitized != camera_id:
        registry_keys.append(f"{REGISTRY_PREFIX}{sanitized}")
    try:
        heartbeat = _decode(await client.get(f"{HEARTBEAT_PREFIX}{camera_id}"))
        owner: dict[str, Any] = {}
        for key in registry_keys:
            owner = _decode(await client.get(key))
            if owner:
                break
    except RedisError:
        logger.warning("redis unavailable while reading stream URL for %s", camera_id)
        return None
    finally:
        await client.aclose()
    payload = heartbeat.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    return owner.get("mjpeg_url") or payload.get("mjpeg_url")


async def get_worker_status() -> list[dict[str, Any]]:
    client = _client()
    if client is None:
        return []
    heartbeats: dict[str, dict[str, Any]] = {}
    owners: dict[str, dict[str, Any]] = {}
    try:
        async for key in client.scan_iter(match=f"{HEARTBEAT_PREFIX}*"):
            camera_id = str(key).removeprefix(HEARTBEAT_PREFIX)
            heartbeats[camera_id] = _decode(await client.get(key))
        async for key in client.scan_iter(match=f"{REGISTRY_PREFIX}*"):
            camera_id = str(key).removeprefix(REGISTRY_PREFIX)
            owners[camera_id] = _decode(await client.get(key))
    except RedisError:
        logger.warning("redis unavailable while reading worker status")
        return []
    finally:
        await client.aclose()

    camera_ids = set(heartbeats) | set(owners)
    cached_ids = {
        str(entry["camera_id"])
        for entry in worker_status.get_cached_status(None)
        if isinstance(entry, dict) and entry.get("camera_id")
    }
    for registry_id in owners:
        for known_id in camera_ids | cached_ids:
            if _sanitized_camera_id(known_id) == registry_id:
                camera_ids.add(known_id)

    workers: list[dict[str, Any]] = []
    for camera_id in sorted(camera_ids):
        heartbeat = heartbeats.get(camera_id, {})
        payload = heartbeat.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        owner = _registry_owner(camera_id, owners)
        cached = worker_status.get_cached_status(camera_id)
        if not isinstance(cached, dict):
            cached = {}
        workers.append(
            {
                "camera_id": camera_id,
                "status": "online" if heartbeat and payload.get("finished") is not True else "offline",
                "fps": _first_present(cached.get("fps"), payload.get("fps")),
                "last_frame_at": payload.get("last_frame_at"),
                "mjpeg_url": owner.get("mjpeg_url") or payload.get("mjpeg_url") or cached.get("mjpeg_url"),
                "pid": _first_present(payload.get("pid"), owner.get("pid"), cached.get("pid")),
                "port": _first_present(owner.get("port"), cached.get("port")),
                "processed_frames": payload.get("processed_frames"),
                "timestamp": _first_present(heartbeat.get("timestamp"), cached.get("timestamp")),
                "frame_latency_ms": _first_present(cached.get("frame_latency_ms"), payload.get("frame_latency_ms")),
                "queue_delay_ms": _first_present(cached.get("queue_delay_ms"), payload.get("queue_delay_ms")),
                "dropped_frames": _first_present(cached.get("dropped_frames"), payload.get("dropped_frames")),
            }
        )
    return workers
