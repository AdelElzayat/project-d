from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, field_validator

from contracts.zone_events import Alert as ContractAlert
from contracts.zone_events import Event as ContractEvent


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

    @field_validator("camera_id")
    @classmethod
    def validate_camera_id(cls, value: str) -> str:
        if not value:
            raise ValueError("camera_id must be a nonempty string")
        return value

    @field_validator("payload")
    @classmethod
    def validate_payload(cls, value: dict[str, Any], info) -> dict[str, Any]:
        message_type = info.data.get("type")
        if message_type == ServerMessageType.EVENT:
            ContractEvent.model_validate(
                {
                    "type": "event",
                    "camera_id": info.data.get("camera_id", ""),
                    "timestamp": info.data.get("timestamp"),
                    "payload": value,
                }
            )
        elif message_type == ServerMessageType.ALERT:
            ContractAlert.model_validate(
                {
                    "type": "alert",
                    "camera_id": info.data.get("camera_id", ""),
                    "timestamp": info.data.get("timestamp"),
                    "payload": value,
                }
            )
        return value


class ClientMessage(BaseModel):
    action: ClientAction
    camera_ids: list[str]
