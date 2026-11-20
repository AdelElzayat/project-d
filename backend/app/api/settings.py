from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.auth import Admin, AdminOrViewer, SessionDep
from app.db.models.app_setting import AppSetting

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingUpsert(BaseModel):
    value: Any
    description: str | None = Field(default=None, max_length=512)


def _setting_out(setting: AppSetting) -> dict:
    return {
        "key": setting.key,
        "value": setting.value,
        "description": setting.description,
        "created_at": setting.created_at,
        "updated_at": setting.updated_at,
    }


@router.get("")
def list_settings(db: SessionDep, current_user: AdminOrViewer):
    settings = db.scalars(select(AppSetting).order_by(AppSetting.key)).all()
    return [_setting_out(setting) for setting in settings]


@router.get("/{key}")
def get_setting(key: str, db: SessionDep, current_user: AdminOrViewer):
    setting = db.get(AppSetting, key)
    if setting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Setting not found")
    return _setting_out(setting)


@router.put("/{key}")
def upsert_setting(
    key: str, setting_data: SettingUpsert, db: SessionDep, current_user: Admin
):
    setting = db.get(AppSetting, key)
    if setting is None:
        setting = AppSetting(key=key, value=setting_data.value, description=setting_data.description)
        db.add(setting)
    else:
        setting.value = setting_data.value
        if "description" in setting_data.model_fields_set:
            setting.description = setting_data.description
    db.commit()
    db.refresh(setting)
    return _setting_out(setting)


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_setting(key: str, db: SessionDep, current_user: Admin):
    setting = db.get(AppSetting, key)
    if setting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Setting not found")
    db.delete(setting)
    db.commit()
