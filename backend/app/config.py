from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "dev-insecure-change-me"
INSECURE_SECRET_KEYS = {
    DEV_SECRET_KEY,
    "REPLACE_WITH_A_LONG_RANDOM_JWT_SECRET",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Object Detection API"
    environment: Literal["development", "staging", "production"] = "development"
    database_url: str | None = None
    redis_url: str | None = None
    credential_key: str | None = None
    secret_key: str = DEV_SECRET_KEY
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    login_rate_limit: str = "5/minute"
    retention_default_max_days: int = 30
    snapshot_root: str | None = None
    worker_status_channel: str = "worker:status"
    aggregation_interval_seconds: int = 300

    @model_validator(mode="after")
    def _validate_production_settings(self) -> "Settings":
        if (
            self.environment in {"staging", "production"}
            and self.secret_key in INSECURE_SECRET_KEYS
        ):
            raise ValueError(
                "SECRET_KEY must be set to a unique value outside development"
            )
        if self.aggregation_interval_seconds < 30:
            raise ValueError("aggregation_interval_seconds must be at least 30")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
