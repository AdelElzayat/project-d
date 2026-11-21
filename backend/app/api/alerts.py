from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, status

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.repositories import alerts as alerts_repo
from app.services.alerts import alert_message, alert_response, persist_alert
from app.services.event_broadcaster import manager
from contracts.zone_events import Alert as ContractAlert

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def ingest_alert(alert: ContractAlert, db: SessionDep, current_user: Admin):
    persisted = persist_alert(db, alert)
    await manager.broadcast(alert_message(persisted))
    return alert_response(persisted)


@router.get("/active")
def list_active_alerts(
    db: SessionDep,
    current_user: AdminOrViewer,
    camera_id: str | None = None,
    zone_id: str | None = None,
    rule_type: str | None = None,
    severity: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    rows = alerts_repo.list_alerts_filtered(
        db,
        camera_id=camera_id,
        zone_id=zone_id,
        rule_type=rule_type,
        severity=severity,
        statuses=["active"],
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return [alert_response(row) for row in rows]


@router.get("/history")
def list_alert_history(
    db: SessionDep,
    current_user: AdminOrViewer,
    camera_id: str | None = None,
    zone_id: str | None = None,
    rule_type: str | None = None,
    severity: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    rows = alerts_repo.list_alerts_filtered(
        db,
        camera_id=camera_id,
        zone_id=zone_id,
        rule_type=rule_type,
        severity=severity,
        statuses=["acknowledged", "resolved"],
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return [alert_response(row) for row in rows]


@router.post("/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: str, db: SessionDep, current_user: Admin):
    alert = alerts_repo.acknowledge_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    await manager.broadcast(alert_message(alert))
    return alert_response(alert)
