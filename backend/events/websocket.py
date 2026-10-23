import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List

from ..events import models, schemas
from ..database import get_db_session
# Note: get_db_session is used for dependency injection, not directly in websocket


router = APIRouter(prefix="/ws", tags=["websocket"])

# Track active WebSocket connections
active_connections: List[WebSocket] = []


router.dependency_overrides = {}


@router.websocket("")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for live event pushes."""
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            # Keep connection alive, wait for client messages
            data = await websocket.receive_text()
            # Echo or handle client messages if needed
            await websocket.send_text(data)
    except WebSocketDisconnect:
        active_connections.remove(websocket)


async def broadcast_event(event: models.Event):
    """Broadcast a new event to all connected WebSocket clients."""
    event_schema = {
        "id": event.id,
        "kind": event.kind,
        "payload": event.payload,
        "received_at": event.received_at.isoformat() if event.received_at else None,
        "status": event.status,
        "snapshot_path": event.snapshot_path,
    }
    message = event_schema.__dict__ if hasattr(event_schema, '__dict__') else str(event_schema)

    disconnected = []
    for connection in active_connections:
        try:
            await connection.send_json(message)
        except Exception:
            disconnected.append(connection)

    # Remove disconnected clients
    for connection in disconnected:
        if connection in active_connections:
            active_connections.remove(connection)