from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, model_validator

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.repositories import lines as line_repo
from app.repositories.cameras import get_camera
from contracts.zone_events import LineGeometry, RuleType

router = APIRouter()


class LineCreate(BaseModel):
    camera_id: str
    name: str
    geometry: LineGeometry
    rule_type: RuleType = RuleType.LINE_CROSSING
    enabled: bool = True
    cooldown_ms: int | None = None

    @model_validator(mode="after")
    def validate_rule(self) -> "LineCreate":
        if self.rule_type != RuleType.LINE_CROSSING:
            raise ValueError("Line resources require line_crossing rules.")
        return self


class LineUpdate(BaseModel):
    name: str | None = None
    geometry: LineGeometry | None = None
    rule_type: RuleType | None = None
    enabled: bool | None = None
    cooldown_ms: int | None = None

    @model_validator(mode="after")
    def validate_rule(self) -> "LineUpdate":
        if self.rule_type is not None and self.rule_type != RuleType.LINE_CROSSING:
            raise ValueError("Line resources require line_crossing rules.")
        return self


def _line_out(line) -> dict:
    return {
        "line_id": line.line_id,
        "camera_id": line.camera_id,
        "name": line.name,
        "geometry": line.geometry,
        "rule_type": line.rule_type,
        "enabled": line.enabled,
        "cooldown_ms": line.cooldown_ms,
        "created_at": line.created_at.isoformat() if line.created_at else None,
        "updated_at": line.updated_at.isoformat() if line.updated_at else None,
    }


@router.get("/lines")
def list_lines(
    db: SessionDep, current_user: AdminOrViewer, camera_id: str | None = None
):
    lines = line_repo.list_lines(db, camera_id=camera_id)
    return {"lines": [_line_out(line) for line in lines]}


@router.post("/lines", status_code=status.HTTP_201_CREATED)
def create_line(
    line_data: LineCreate,
    db: SessionDep,
    current_user: Admin,
):
    if get_camera(db, line_data.camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    line = line_repo.create_line(db, line_data.model_dump(mode="json"))
    return _line_out(line)


@router.get("/lines/{line_id}")
def get_line(line_id: str, db: SessionDep, current_user: AdminOrViewer):
    line = line_repo.get_line(db, line_id)
    if line is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Line not found")
    return _line_out(line)


@router.put("/lines/{line_id}")
def update_line(
    line_id: str,
    line_data: LineUpdate,
    db: SessionDep,
    current_user: Admin,
):
    line = line_repo.get_line(db, line_id)
    if line is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Line not found")
    update_data = {
        key: value
        for key, value in line_data.model_dump(mode="json").items()
        if value is not None
    }
    line = line_repo.update_line(db, line_id, update_data)
    return _line_out(line)


@router.delete("/lines/{line_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_line(line_id: str, db: SessionDep, current_user: Admin):
    deleted = line_repo.delete_line(db, line_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Line not found")