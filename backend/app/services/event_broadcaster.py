from __future__ import annotations

import asyncio
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[WebSocket, asyncio.Queue[dict[str, Any]]] = {}

    async def connect(self, websocket: WebSocket) -> asyncio.Queue[dict[str, Any]]:
        await websocket.accept()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._connections[websocket] = queue
        return queue

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.pop(websocket, None)

    async def broadcast(self, message: dict[str, Any]) -> None:
        for queue in list(self._connections.values()):
            queue.put_nowait(message)

    @property
    def count(self) -> int:
        return len(self._connections)


manager = ConnectionManager()
