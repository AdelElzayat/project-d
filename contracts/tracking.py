from pydantic import BaseModel


class Track(BaseModel):
    track_id: int
    class_id: int
    confidence: float
    bbox: tuple[float, float, float, float]


class FrameResult(BaseModel):
    frame_id: int
    timestamp: float
    tracks: list[Track]
    