from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.zone import Zone


def get_zone(db: Session, zone_id: str) -> Zone | None:
    return db.get(Zone, zone_id)


def list_zones(
    db: Session, skip: int = 0, limit: int = 100, camera_id: str | None = None
) -> list[Zone]:
    query = select(Zone)
    if camera_id:
        query = query.where(Zone.camera_id == camera_id)
    return db.scalars(query.offset(skip).limit(limit)).all()


def create_zone(db: Session, zone_data: dict[str, Any]) -> Zone:
    zone = Zone(**zone_data)
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone


def update_zone(
    db: Session, zone_id: str, zone_data: dict[str, Any]
) -> Zone | None:
    zone = db.get(Zone, zone_id)
    if zone is None:
        return None
    for key, value in zone_data.items():
        setattr(zone, key, value)
    db.commit()
    db.refresh(zone)
    return zone


def delete_zone(db: Session, zone_id: str) -> bool:
    zone = db.get(Zone, zone_id)
    if zone is None:
        return False
    db.delete(zone)
    db.commit()
    return True
