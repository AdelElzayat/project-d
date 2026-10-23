from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    kind: str = Field(..., description="The type/category of event")
    payload: Optional[dict] = Field(
        None, description="Optional free-form event data"
    )
    snapshot_path: Optional[str] = Field(
        None, description="Path to associated snapshot file"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "kind": "detection",
                "payload": {"object": "car"},
                "snapshot_path": "/snapshots/123.jpg",
            }
        }
    }


class EventResponse(BaseModel):
    id: int
    kind: str
    payload: Optional[dict]
    received_at: datetime
    processed_at: Optional[datetime]
    status: str
    snapshot_path: Optional[str]

    model_config = {"from_attributes": True}


class EventListFilters(BaseModel):
    kind: Optional[str] = Field(None, description="Filter by event kind")
    status: Optional[str] = Field(None, description="Filter by status")
    received_after: Optional[datetime] = Field(
        None, description="Filter events received after this timestamp"
    )
    received_before: Optional[datetime] = Field(
        None, description="Filter events received before this timestamp"
    )
    limit: int = Field(
        50, ge=1, le=1000, description="Maximum number of events to return"
    )
    offset: int = Field(
        0, ge=0, description="Number of events to skip"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "kind": "detection",
                "status": "processed",
                "limit": 20,
                "offset": 0,
            }
        }
    }


class RetentionConfigCreate(BaseModel):
    kind: str = Field(..., description="Event kind this retention rule applies to")
    max_days: int = Field(
        ..., ge=1, le=365, description="Maximum retention period in days"
    )


class RetentionConfigResponse(RetentionConfigCreate):
    id: int
    is_active: bool
    updated_at: datetime

    model_config = {"from_attributes": True}