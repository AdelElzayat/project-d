from datetime import datetime

from fastapi import APIRouter, HTTPException, status

from app.api.auth import AdminOrViewer, SessionDep
from app.repositories import analytics as analytics_repo

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/counts-over-time")
def counts_over_time(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
    bucket: str = "hour",
):
    try:
        return analytics_repo.counts_over_time(
            db, since=since, until=until, camera_id=camera_id, bucket=bucket
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.get("/counts-per-class")
def counts_per_class(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
):
    return analytics_repo.counts_per_class(
        db, since=since, until=until, camera_id=camera_id
    )


@router.get("/counts-per-zone")
def counts_per_zone(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
):
    return analytics_repo.counts_per_zone(
        db, since=since, until=until, camera_id=camera_id
    )


@router.get("/zone-entry-exit")
def zone_entry_exit_analytics(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
):
    return analytics_repo.zone_entry_exit_analytics(
        db, since=since, until=until, camera_id=camera_id
    )


@router.get("/dwell-time")
def dwell_time_analytics(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
):
    return analytics_repo.dwell_time_analytics(
        db, since=since, until=until, camera_id=camera_id
    )


@router.get("/alerts-per-day")
def alerts_per_day(
    db: SessionDep,
    current_user: AdminOrViewer,
    since: datetime | None = None,
    until: datetime | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
):
    return analytics_repo.alerts_per_day(
        db, since=since, until=until, camera_id=camera_id, zone_id=zone_id
    )
