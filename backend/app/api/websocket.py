from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.ws_messages import ClientAction, ClientMessage, ServerMessage
from app.services.event_broadcaster import manager

logger = logging.getLogger(__name__)

router = APIRouter()

_clients: dict[WebSocket, set[str]] = {}


def _handle_client_message(
    websocket: WebSocket, payload: dict[str, object]
) -> None:
    try:
        client_message = ClientMessage.model_validate(payload)
    except ValidationError:
        logger.debug("ignoring invalid client message: %r", payload)
        return
    if client_message.action == ClientAction.SUBSCRIBE:
        _clients[websocket].update(client_message.camera_ids)
    elif client_message.action == ClientAction.UNSUBSCRIBE:
        _clients[websocket].difference_update(client_message.camera_ids)


@router.websocket("/ws")
async def websocket_gateway(websocket: WebSocket) -> None:
    queue = await manager.connect(websocket)
    _clients[websocket] = set()
    task_broadcast = asyncio.create_task(queue.get())
    task_client = asyncio.create_task(websocket.receive_text())
    try:
        while True:
            done, _ = await asyncio.wait(
                (task_broadcast, task_client),
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in done:
                exc = task.exception()
                if isinstance(exc, WebSocketDisconnect):
                    raise exc
                if exc is not None:
                    logger.debug("websocket task failed: %r", exc)
                elif task is task_client:
                    payload = task.result()
                    try:
                        decoded = json.loads(payload)
                    except (TypeError, ValueError):
                        logger.debug("ignoring non-JSON client message: %r", payload)
                    else:
                        if isinstance(decoded, dict):
                            _handle_client_message(websocket, decoded)
                else:
                    payload = task.result()
                    try:
                        message = ServerMessage.model_validate(payload)
                    except ValidationError:
                        logger.debug("ignoring invalid server message: %r", payload)
                    else:
                        if not _clients[websocket] or message.camera_id in _clients[websocket]:
                            await websocket.send_text(message.model_dump_json())
                if task is task_client:
                    task_client = asyncio.create_task(websocket.receive_text())
                else:
                    task_broadcast = asyncio.create_task(queue.get())
    except WebSocketDisconnect:
        pass
    finally:
        task_broadcast.cancel()
        task_client.cancel()
        await asyncio.gather(task_broadcast, task_client, return_exceptions=True)
        _clients.pop(websocket, None)
        manager.disconnect(websocket)
