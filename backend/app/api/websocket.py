from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.ws_messages import ClientAction, ClientMessage, ServerMessage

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
    await websocket.accept()
    _clients[websocket] = set()
    try:
        while True:
            subscriber = websocket.app.state.redis_subscriber
            task_queue = asyncio.create_task(subscriber.queue.get())
            task_client = asyncio.create_task(websocket.receive_text())
            try:
                done, pending = await asyncio.wait(
                    (task_queue, task_client),
                    timeout=0.25,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            except BaseException:
                task_queue.cancel()
                task_client.cancel()
                raise
            for task in done:
                if task.cancelled():
                    continue
                exc = task.exception()
                if exc is not None:
                    logger.debug("websocket task failed: %r", exc)
                    continue
                payload = task.result()
                if isinstance(payload, dict):
                    _handle_client_message(websocket, payload)
                else:
                    try:
                        message = ServerMessage.model_validate(payload)
                    except ValidationError:
                        logger.debug("ignoring invalid server message: %r", payload)
                        continue
                    if not _clients[websocket] or message.camera_id in _clients[websocket]:
                        await websocket.send_text(message.model_dump_json())
            for task in pending:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    except WebSocketDisconnect:
        _clients.pop(websocket, None)
    finally:
        _clients.pop(websocket, None)
