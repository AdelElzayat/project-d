"""Week 1 Detection contract draft, pending team review."""

from math import isfinite

from pydantic import BaseModel, Field, field_validator


class Detection(BaseModel):
    """One object detected in a camera frame."""

    camera_id: str = Field(min_length=1)
    class_id: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: tuple[float, float, float, float] = Field(
        description="(x1, y1, x2, y2) in original-frame pixels; origin top-left."
    )

    @field_validator("bbox")
    @classmethod
    def validate_bbox(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        x1, y1, x2, y2 = value
        if not all(isfinite(coordinate) for coordinate in value):
            raise ValueError("Bounding-box coordinates must be finite.")
        if not (0 <= x1 < x2 and 0 <= y1 < y2):
            raise ValueError("Bounding box requires 0 <= x1 < x2 and 0 <= y1 < y2.")
        return value