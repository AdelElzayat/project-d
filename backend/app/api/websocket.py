from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from jwt import PyJWTError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import SessionDep, _decode_token
from app.db.models.user import User
from app.schemas.ws_messages import ClientAction, ClientMessage, ServerMessage
from app.services.event_broadcaster import manager
from app.services.token_revocation import is_revoked

logger = logging.getLogger(__name__)

router = APIRouter()

_clients: dict[WebSocket, set[str]] = {}


def _bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def _db_user(db: Session, user_id: str) -> User | None:
    try:
        return db.get(User, user_id)
    except SQLAlchemyError:
        logger.debug("could not verify websocket user %s", user_id, exc_info=True)
        return None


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
async def websocket_gateway(
    websocket: WebSocket, db: SessionDep, token: str | None = Query(default=None)
) -> None:
    auth_token = token or _bearer_token(websocket.headers.get("authorization"))
    if not auth_token:
        await websocket.close(code=4401, reason="Missing access token")
        return
    try:
        payload = _decode_token(auth_token)
    except PyJWTError:
        await websocket.close(code=4401, reason="Invalid access token")
        return
    if payload.get("type") != "access" or not payload.get("sub"):
        await websocket.close(code=4401, reason="Invalid access token")
        return
    if is_revoked(payload):
        await websocket.close(code=4401, reason="Token has been revoked")
        return
    user = _db_user(db, str(payload["sub"]))
    if user is None:
        await websocket.close(code=4401, reason="User not found")
        return
    if user.role not in {"admin", "viewer"}:
        await websocket.close(code=4403, reason="Insufficient role")
        return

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
