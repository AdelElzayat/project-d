from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, model_validator

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.repositories import zones as zone_repo
from app.repositories.cameras import get_camera
from contracts.zone_events import LineGeometry, PolygonGeometry, RuleType

router = APIRouter()

_threshold_rules = {
    RuleType.COUNT_THRESHOLD,
    RuleType.OCCUPANCY_THRESHOLD,
    RuleType.DWELL_TIME,
    RuleType.STOPPED_TIME,
    RuleType.SPEED_LIMIT,
}


class ZoneCreate(BaseModel):
    camera_id: str
    name: str
    geometry: PolygonGeometry | LineGeometry
    rule_type: RuleType
    enabled: bool = True
    threshold: float | None = None
    cooldown_ms: int | None = None

    @model_validator(mode="after")
    def validate_rule_geometry(self) -> "ZoneCreate":
        if self.rule_type == RuleType.LINE_CROSSING:
            if not isinstance(self.geometry, LineGeometry):
                raise ValueError("Line-crossing rules require line geometry.")
        elif not isinstance(self.geometry, PolygonGeometry):
            raise ValueError(f"Rule {self.rule_type.value} requires polygon geometry.")
        if self.rule_type in _threshold_rules and self.threshold is None:
            raise ValueError(f"Rule {self.rule_type.value} requires a threshold.")
        if self.rule_type not in _threshold_rules and self.threshold is not None:
            raise ValueError(f"Rule {self.rule_type.value} does not use a threshold.")
        return self


class ZoneUpdate(BaseModel):
    name: str | None = None
    geometry: PolygonGeometry | LineGeometry | None = None
    rule_type: RuleType | None = None
    enabled: bool | None = None
    threshold: float | None = None
    cooldown_ms: int | None = None

    @model_validator(mode="after")
    def validate_rule_geometry(self) -> "ZoneUpdate":
        if self.rule_type is not None and self.geometry is not None:
            if self.rule_type == RuleType.LINE_CROSSING:
                if not isinstance(self.geometry, LineGeometry):
                    raise ValueError("Line-crossing rules require line geometry.")
            elif not isinstance(self.geometry, PolygonGeometry):
                raise ValueError(f"Rule {self.rule_type.value} requires polygon geometry.")
        if self.rule_type is not None and "threshold" in self.model_fields_set:
            if self.rule_type in _threshold_rules and self.threshold is None:
                raise ValueError(f"Rule {self.rule_type.value} requires a threshold.")
            if self.rule_type not in _threshold_rules and self.threshold is not None:
                raise ValueError(f"Rule {self.rule_type.value} does not use a threshold.")
        return self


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
def list_zones(
    db: SessionDep, current_user: AdminOrViewer, camera_id: str | None = None
):
    zones = zone_repo.list_zones(db, camera_id=camera_id)
    return {"zones": [_zone_out(zone) for zone in zones]}


@router.post("/zones", status_code=status.HTTP_201_CREATED)
def create_zone(
    zone_data: ZoneCreate,
    db: SessionDep,
    current_user: Admin,
):
    if get_camera(db, zone_data.camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    zone = zone_repo.create_zone(db, zone_data.model_dump(mode="json"))
    return _zone_out(zone)


@router.get("/zones/{zone_id}")
def get_zone(zone_id: str, db: SessionDep, current_user: AdminOrViewer):
    zone = zone_repo.get_zone(db, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    return _zone_out(zone)


@router.put("/zones/{zone_id}")
def update_zone(
    zone_id: str,
    zone_data: ZoneUpdate,
    db: SessionDep,
    current_user: Admin,
):
    zone = zone_repo.get_zone(db, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    update_data = {
        key: value
        for key, value in zone_data.model_dump(mode="json").items()
        if value is not None
    }
    zone = zone_repo.update_zone(db, zone_id, update_data)
    return _zone_out(zone)


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: str, db: SessionDep, current_user: Admin):
    deleted = zone_repo.delete_zone(db, zone_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")