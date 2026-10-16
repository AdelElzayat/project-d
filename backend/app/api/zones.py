from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.auth import AdminOrOperator, CurrentUser, SessionDep
from app.repositories import zones as zone_repo
from app.repositories.cameras import get_camera

router = APIRouter()


class ZoneCreate(BaseModel):
    camera_id: str
    name: str
    geometry: dict | None = None
    rule_type: str | None = None
    enabled: bool = True
    threshold: float | None = None
    cooldown_ms: int | None = None


class ZoneUpdate(BaseModel):
    name: str | None = None
    geometry: dict | None = None
    rule_type: str | None = None
    enabled: bool | None = None
    threshold: float | None = None
    cooldown_ms: int | None = None


def _zone_out(zone) -> dict:
    return {
        "zone_id": zone.zone_id,
        "camera_id": zone.camera_id,
        "name": zone.name,
        "geometry": zone.geometry,
        "rule_type": zone.rule_type,
        "enabled": zone.enabled,
        "threshold": zone.threshold,
        "cooldown_ms": zone.cooldown_ms,
        "created_at": zone.created_at.isoformat() if zone.created_at else None,
        "updated_at": zone.updated_at.isoformat() if zone.updated_at else None,
    }


@router.get("/zones")
def list_zones(db: SessionDep, current_user: CurrentUser):
    zones = zone_repo.list_zones(db)
    return {"zones": [_zone_out(zone) for zone in zones]}


@router.post("/zones", status_code=status.HTTP_201_CREATED)
def create_zone(
    zone_data: ZoneCreate,
    db: SessionDep,
    current_user: AdminOrOperator,
):
    if get_camera(db, zone_data.camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    zone = zone_repo.create_zone(db, zone_data.model_dump())
    return _zone_out(zone)


@router.get("/zones/{zone_id}")
def get_zone(zone_id: str, db: SessionDep, current_user: CurrentUser):
    zone = zone_repo.get_zone(db, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    return _zone_out(zone)


@router.put("/zones/{zone_id}")
def update_zone(
    zone_id: str,
    zone_data: ZoneUpdate,
    db: SessionDep,
    current_user: AdminOrOperator,
):
    zone = zone_repo.get_zone(db, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    update_data = {key: value for key, value in zone_data.model_dump().items() if value is not None}
    zone = zone_repo.update_zone(db, zone_id, update_data)
    return _zone_out(zone)


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: str, db: SessionDep, current_user: AdminOrOperator):
    deleted = zone_repo.delete_zone(db, zone_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")