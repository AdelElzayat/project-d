from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List

from ..database import get_db_session as get_db
from ..events import models, schemas


router = APIRouter(prefix="/events", tags=["events"])



@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.EventResponse,
)
async def ingest_event(
    request: Request,
    event_in: schemas.EventCreate,
    db: AsyncSession = Depends(get_db),
):
    """Ingest a new event with validation."""
    # Validate kind is non-empty
    if not event_in.kind or not event_in.kind.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Kind must be a non-empty string",
        )

    # Create the event
    db_event = models.Event(
        kind=event_in.kind.strip(),
        payload=event_in.payload,
        snapshot_path=event_in.snapshot_path,
        status="pending",
    )

    db.add(db_event)
    await db.commit()
    await db.refresh(db_event)

    # TODO: Process event asynchronously (e.g., publish to Redis queue, trigger worker)

    return db_event


@router.get(
    "",
    response_model=List[schemas.EventResponse],
)
async def list_events(
    filters: schemas.EventListFilters = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """List events with optional filters."""
    query = select(models.Event)

    # Apply filters
    if filters.kind:
        query = query.where(models.Event.kind == filters.kind)

    if filters.status:
        query = query.where(models.Event.status == filters.status)

    if filters.received_after:
        query = query.where(models.Event.received_at >= filters.received_after)

    if filters.received_before:
        query = query.where(models.Event.received_at <= filters.received_before)

    # Apply pagination
    query = query.offset(filters.offset).limit(filters.limit)

    # Execute query
    result = await db.execute(query)
    events = result.scalars().all()

    return events