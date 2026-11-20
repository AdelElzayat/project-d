from enum import Enum

from pydantic import BaseModel, Field

from contracts.zone_events import Event


class MovementDirection(str, Enum):
    UNKNOWN = "unknown"
    STATIONARY = "stationary"
    RIGHT = "right"
    DOWN_RIGHT = "down_right"
    DOWN = "down"
    DOWN_LEFT = "down_left"
    LEFT = "left"
    UP_LEFT = "up_left"
    UP = "up"
    UP_RIGHT = "up_right"


class TrackMovement(BaseModel):
    track_id: int
    class_id: int = Field(ge=0)
    camera_id: str = Field(min_length=1)
    direction: MovementDirection


class AnalyticsResult(BaseModel):
    current_counts: dict[int, int]
    total_unique_counts: dict[int, int]
    movements: list[TrackMovement]
    events: list[Event] = Field(default_factory=list)
    zone_counts: dict[str, dict[int, int]] = Field(default_factory=dict)
