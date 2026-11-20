from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.db.models.rule_config import RuleConfig
from contracts.zone_events import ALERT_RULE_TYPES, AlertSeverity, RuleType

router = APIRouter(prefix="/rules", tags=["rules"])

_threshold_rules = {
    RuleType.COUNT_THRESHOLD,
    RuleType.OCCUPANCY_THRESHOLD,
    RuleType.DWELL_TIME,
    RuleType.STOPPED_TIME,
    RuleType.SPEED_LIMIT,
}


class RuleConfigCreate(BaseModel):
    camera_id: str = Field(min_length=1, max_length=128)
    zone_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=1, max_length=128)
    rule_type: RuleType
    enabled: bool = True
    threshold: float | None = None
    cooldown_ms: int | None = Field(default=None, ge=0)
    severity: AlertSeverity = AlertSeverity.WARNING
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_rule_type(self) -> "RuleConfigCreate":
        if self.rule_type not in ALERT_RULE_TYPES:
            supported = ", ".join(sorted(rule.value for rule in ALERT_RULE_TYPES))
            raise ValueError(f"Rule type must be one of: {supported}.")
        return self

    @model_validator(mode="after")
    def validate_threshold(self) -> "RuleConfigCreate":
        if self.rule_type in _threshold_rules and self.threshold is None:
            raise ValueError(f"Rule {self.rule_type.value} requires a threshold.")
        if self.rule_type not in _threshold_rules and self.threshold is not None:
            raise ValueError(f"Rule {self.rule_type.value} does not use a threshold.")
        return self


class RuleConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    zone_id: str | None = Field(default=None, max_length=36)
    rule_type: RuleType | None = None
    enabled: bool | None = None
    threshold: float | None = None
    cooldown_ms: int | None = Field(default=None, ge=0)
    severity: AlertSeverity | None = None
    metadata: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_rule_type(self) -> "RuleConfigUpdate":
        if self.rule_type is not None and self.rule_type not in ALERT_RULE_TYPES:
            supported = ", ".join(sorted(rule.value for rule in ALERT_RULE_TYPES))
            raise ValueError(f"Rule type must be one of: {supported}.")
        return self

    @model_validator(mode="after")
    def validate_threshold(self) -> "RuleConfigUpdate":
        if self.rule_type is not None and "threshold" in self.model_fields_set:
            if self.rule_type in _threshold_rules and self.threshold is None:
                raise ValueError(f"Rule {self.rule_type.value} requires a threshold.")
            if self.rule_type not in _threshold_rules and self.threshold is not None:
                raise ValueError(f"Rule {self.rule_type.value} does not use a threshold.")
        return self


def _rule_data(data: dict[str, Any]) -> dict[str, Any]:
    if "metadata" in data:
        data["config_metadata"] = data.pop("metadata")
    return data


def _rule_out(config: RuleConfig) -> dict[str, Any]:
    return {
        "config_id": config.config_id,
        "camera_id": config.camera_id,
        "zone_id": config.zone_id,
        "name": config.name,
        "rule_type": config.rule_type,
        "enabled": config.enabled,
        "threshold": config.threshold,
        "cooldown_ms": config.cooldown_ms,
        "severity": config.severity,
        "metadata": config.config_metadata or {},
        "created_at": config.created_at,
        "updated_at": config.updated_at,
    }


@router.get("")
def list_rules(db: SessionDep, current_user: AdminOrViewer, camera_id: str | None = None):
    query = select(RuleConfig)
    if camera_id:
        query = query.where(RuleConfig.camera_id == camera_id)
    configs = db.scalars(query.order_by(RuleConfig.name)).all()
    return [_rule_out(config) for config in configs]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_rule(rule_data: RuleConfigCreate, db: SessionDep, current_user: Admin):
    config = RuleConfig(**_rule_data(rule_data.model_dump(mode="json")))
    db.add(config)
    db.commit()
    db.refresh(config)
    return _rule_out(config)


@router.get("/{config_id}")
def get_rule(config_id: str, db: SessionDep, current_user: AdminOrViewer):
    config = db.get(RuleConfig, config_id)
    if config is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule config not found")
    return _rule_out(config)


@router.patch("/{config_id}")
def update_rule(config_id: str, rule_data: RuleConfigUpdate, db: SessionDep, current_user: Admin):
    config = db.get(RuleConfig, config_id)
    if config is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule config not found")
    data = _rule_data(rule_data.model_dump(mode="json", exclude_unset=True))
    for key, value in data.items():
        setattr(config, key, value)
    db.commit()
    db.refresh(config)
    return _rule_out(config)


@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(config_id: str, db: SessionDep, current_user: Admin):
    config = db.get(RuleConfig, config_id)
    if config is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule config not found")
    db.delete(config)
    db.commit()
