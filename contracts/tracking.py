from pydantic import BaseModel, Field


class Track(BaseModel):
    track_id: int
    class_id: int = Field(ge=0)
    confidence: float
    bbox: tuple[float, float, float, float]
    camera_id: str = Field(min_length=1)


class FrameResult(BaseModel):
    frame_id: int
    timestamp: float
    tracks: list[Track]
    camera_id: str = Field(min_length=1)
