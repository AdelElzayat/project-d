from datetime import datetime

from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.auth import CurrentUser, SessionDep
from app.db.models.minute_aggregate import MinuteAggregate

router = APIRouter(prefix="/aggregates", tags=["aggregates"])


class AggregateIngest(BaseModel):
    camera_id: str = Field(min_length=1, max_length=128)
    metric_name: str = Field(min_length=1, max_length=64)
    bucket_start: datetime
    value: int
    granularity: str = Field(default="minute", max_length=16)


def _aggregate_out(aggregate: MinuteAggregate) -> dict:
    return {
        "aggregate_id": aggregate.aggregate_id,
        "camera_id": aggregate.camera_id,
        "metric_name": aggregate.metric_name,
        "bucket_start": aggregate.bucket_start,
        "value": aggregate.value,
        "granularity": aggregate.granularity,
        "created_at": aggregate.created_at,
        "updated_at": aggregate.updated_at,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def ingest_aggregate(aggregate: AggregateIngest, db: SessionDep, current_user: CurrentUser):
    existing = db.scalar(
        select(MinuteAggregate).where(
            MinuteAggregate.camera_id == aggregate.camera_id,
            MinuteAggregate.metric_name == aggregate.metric_name,
            MinuteAggregate.bucket_start == aggregate.bucket_start,
            MinuteAggregate.granularity == aggregate.granularity,
        )
    )
    if existing is None:
        row = MinuteAggregate(**aggregate.model_dump())
        db.add(row)
    else:
        existing.value = aggregate.value
        row = existing
    db.commit()
    db.refresh(row)
    return _aggregate_out(row)
