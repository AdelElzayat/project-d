from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Object Detection API"
    environment: Literal["development", "staging", "production"] = "development"
    database_url: str | None = None
    redis_url: str | None = None
    credential_key: str | None = None
    secret_key: str = "dev-insecure-change-me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    login_rate_limit: str = "5/minute"
    retention_default_max_days: int = 30
    snapshot_root: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
