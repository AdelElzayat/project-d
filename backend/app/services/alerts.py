from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.db.models.alert import Alert
from app.db.session import get_engine
from contracts.zone_events import Alert as ContractAlert


def persist_alert(db: Session, contract_alert: ContractAlert) -> Alert:
    payload = contract_alert.payload
    alert = db.get(Alert, payload.alert_id)
    if alert is not None:
        return alert
    alert = Alert(
        alert_id=payload.alert_id,
        camera_id=contract_alert.camera_id,
        event_id=payload.event_id,
        zone_id=payload.zone_id,
        rule_type=payload.rule_type.value,
        event_type=payload.event_type.value,
        severity=payload.severity.value,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        triggered_at=payload.triggered_at,
        resolved_at=payload.resolved_at,
        track_id=payload.track_id,
        class_id=payload.class_id,
        value=payload.value,
        threshold=payload.threshold,
        source=payload.source,
        alert_metadata=payload.metadata,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def persist_alert_message(message: dict[str, Any]) -> Alert | None:
    if message.get("type") != "alert":
        return None
    contract_alert = ContractAlert.model_validate(message)
    with Session(get_engine()) as db:
        return persist_alert(db, contract_alert)


def alert_message(alert: Alert) -> dict[str, Any]:
    triggered_at = alert.triggered_at.isoformat()
    return {
        "type": "alert",
        "camera_id": alert.camera_id,
        "timestamp": triggered_at,
        "payload": {
            "alert_id": alert.alert_id,
            "zone_id": alert.zone_id,
            "event_id": alert.event_id,
            "rule_type": alert.rule_type,
            "event_type": alert.event_type,
            "severity": alert.severity,
            "title": alert.title,
            "description": alert.description,
            "status": alert.status,
            "triggered_at": triggered_at,
            "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
            "track_id": alert.track_id,
            "class_id": alert.class_id,
            "value": alert.value,
            "threshold": alert.threshold,
            "source": alert.source,
            "metadata": alert.alert_metadata or {},
        },
    }


def alert_response(alert: Alert) -> dict[str, Any]:
    return {
        "alert_id": alert.alert_id,
        "camera_id": alert.camera_id,
        "event_id": alert.event_id,
        "zone_id": alert.zone_id,
        "rule_type": alert.rule_type,
        "event_type": alert.event_type,
        "severity": alert.severity,
        "title": alert.title,
        "description": alert.description,
        "status": alert.status,
        "triggered_at": alert.triggered_at,
        "resolved_at": alert.resolved_at,
        "track_id": alert.track_id,
        "class_id": alert.class_id,
        "value": alert.value,
        "threshold": alert.threshold,
        "source": alert.source,
        "alert_metadata": alert.alert_metadata or {},
        "created_at": alert.created_at,
    }
