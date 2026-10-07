from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel


class ServerMessageType(str, Enum):
    TRACKS = "tracks"
    COUNTS = "counts"
    EVENT = "event"
    ALERT = "alert"
    CAMERA_STATUS = "camera_status"
    HEARTBEAT = "heartbeat"


class ClientAction(str, Enum):
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"


class ServerMessage(BaseModel):
    type: ServerMessageType
    camera_id: str
    timestamp: datetime
    payload: dict[str, Any]


class ClientMessage(BaseModel):
    action: ClientAction
    camera_ids: list[str]
