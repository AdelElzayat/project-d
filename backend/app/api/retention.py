from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.auth import AdminOrOperator, SessionDep
from app.config import get_settings
from app.db.models.retention_config import RetentionConfig
from app.services.retention import run_retention_cleanup

router = APIRouter(prefix="/retention", tags=["retention"])


class RetentionConfigCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=64)
    max_days: int = Field(default=30, ge=1, le=365)
    enabled: bool = True


class RetentionConfigUpdate(BaseModel):
    max_days: int | None = Field(default=None, ge=1, le=365)
    enabled: bool | None = None


def _retention_out(config: RetentionConfig) -> dict:
    return {
        "config_id": config.config_id,
        "event_type": config.event_type,
        "max_days": config.max_days,
        "enabled": config.enabled,
        "created_at": config.created_at,
        "updated_at": config.updated_at,
    }


@router.get("")
def list_retention_configs(db: SessionDep, current_user: AdminOrOperator):
    configs = db.scalars(select(RetentionConfig).order_by(RetentionConfig.event_type)).all()
    return [_retention_out(config) for config in configs]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_retention_config(
    config_data: RetentionConfigCreate, db: SessionDep, current_user: AdminOrOperator
):
    existing = db.scalar(
        select(RetentionConfig).where(RetentionConfig.event_type == config_data.event_type)
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Retention config already exists")
    config = RetentionConfig(**config_data.model_dump())
    db.add(config)
    db.commit()
    db.refresh(config)
    return _retention_out(config)


@router.post("/cleanup")
def cleanup_retention(db: SessionDep, current_user: AdminOrOperator):
    snapshot_root = get_settings().snapshot_root
    if not snapshot_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SNAPSHOT_ROOT is not configured",
        )
    return run_retention_cleanup(db, snapshot_root=Path(snapshot_root))


@router.patch("/{config_id}")
def update_retention_config(
    config_id: str,
    config_data: RetentionConfigUpdate,
    db: SessionDep,
    current_user: AdminOrOperator,
):
    config = db.get(RetentionConfig, config_id)
    if config is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention config not found")
    for key, value in config_data.model_dump(exclude_unset=True).items():
        setattr(config, key, value)
    db.commit()
    db.refresh(config)
    return _retention_out(config)


@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_retention_config(config_id: str, db: SessionDep, current_user: AdminOrOperator):
    config = db.get(RetentionConfig, config_id)
    if config is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention config not found")
    db.delete(config)
    db.commit()
