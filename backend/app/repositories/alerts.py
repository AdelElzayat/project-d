from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.alert import Alert


def list_alerts(db: Session, camera_id: str | None = None, limit: int = 100) -> list[Alert]:
    query = select(Alert)
    if camera_id:
        query = query.where(Alert.camera_id == camera_id)
    return db.scalars(query.limit(limit)).all()


def list_alerts_filtered(
    db: Session,
    *,
    camera_id: str | None = None,
    zone_id: str | None = None,
    rule_type: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    statuses: list[str] | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Alert]:
    query = select(Alert)
    if camera_id:
        query = query.where(Alert.camera_id == camera_id)
    if zone_id:
        query = query.where(Alert.zone_id == zone_id)
    if rule_type:
        query = query.where(Alert.rule_type == rule_type)
    if severity:
        query = query.where(Alert.severity == severity)
    if status:
        query = query.where(Alert.status == status)
    if statuses:
        query = query.where(Alert.status.in_(statuses))
    if since is not None:
        query = query.where(Alert.triggered_at >= since)
    if until is not None:
        query = query.where(Alert.triggered_at <= until)
    query = query.order_by(Alert.triggered_at.desc()).offset(offset).limit(limit)
    return db.scalars(query).all()


def alert_stats(db: Session) -> dict[str, Any]:
    total = db.scalar(select(func.count()).select_from(Alert)) or 0
    by_status = {
        status: count
        for status, count in db.execute(
            select(Alert.status, func.count()).group_by(Alert.status)
        ).all()
    }
    by_severity = {
        severity: count
        for severity, count in db.execute(
            select(Alert.severity, func.count()).group_by(Alert.severity)
        ).all()
    }
    by_rule_type = {
        rule_type: count
        for rule_type, count in db.execute(
            select(Alert.rule_type, func.count()).group_by(Alert.rule_type)
        ).all()
    }
    return {
        "total": total,
        "by_status": by_status,
        "by_severity": by_severity,
        "by_rule_type": by_rule_type,
    }


def get_alert(db: Session, alert_id: str) -> Alert | None:
    return db.get(Alert, alert_id)


def acknowledge_alert(db: Session, alert_id: str) -> Alert | None:
    alert = db.get(Alert, alert_id)
    if alert is None:
        return None
    alert.status = "acknowledged"
    db.commit()
    db.refresh(alert)
    return alert
