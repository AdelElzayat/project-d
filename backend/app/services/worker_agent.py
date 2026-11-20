from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

from app.config import get_settings

COMMAND_CHANNEL = "worker:commands"
HEARTBEAT_PREFIX = "worker:heartbeat:"
REGISTRY_PREFIX = "worker:running:"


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


async def publish_command(command: dict[str, Any]) -> None:
    client = _client()
    if client is None:
        raise RuntimeError("Redis is not configured")
    try:
        await client.publish(COMMAND_CHANNEL, json.dumps(command))
    finally:
        await client.aclose()


async def get_stream_url(camera_id: str) -> str | None:
    client = _client()
    if client is None:
        return None
    try:
        heartbeat = _decode(await client.get(f"{HEARTBEAT_PREFIX}{camera_id}"))
        owner = _decode(await client.get(f"{REGISTRY_PREFIX}{camera_id}"))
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
    finally:
        await client.aclose()

    workers: list[dict[str, Any]] = []
    for camera_id in sorted(set(heartbeats) | set(owners)):
        heartbeat = heartbeats.get(camera_id, {})
        payload = heartbeat.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        owner = owners.get(camera_id, {})
        workers.append(
            {
                "camera_id": camera_id,
                "status": "online" if heartbeat and payload.get("finished") is not True else "offline",
                "fps": payload.get("fps"),
                "last_frame_at": payload.get("last_frame_at"),
                "mjpeg_url": owner.get("mjpeg_url") or payload.get("mjpeg_url"),
                "pid": payload.get("pid", owner.get("pid")),
                "port": owner.get("port"),
                "processed_frames": payload.get("processed_frames"),
                "timestamp": heartbeat.get("timestamp"),
            }
        )
    return workers
