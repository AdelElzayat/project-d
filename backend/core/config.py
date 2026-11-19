from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/project_d",
        description="Database URL for async SQLAlchemy",
    )
    database_echo: bool = Field(
        default=False,
        description="Echo SQL queries for debugging",
    )
    database_pool_size: int = Field(
        default=5,
        ge=1,
        le=50,
        description="Database connection pool size",
    )
    database_max_overflow: int = Field(
        default=10,
        ge=0,
        le=100,
        description="Database max overflow connections",
    )
    secret_key: str = Field(
        default="change-this-secret-key",
        description="Secret key for JWT tokens",
    )
    algorithm: str = Field(
        default="HS256",
        description="Algorithm for JWT tokens",
    )
    access_token_expire_minutes: int = Field(
        default=30,
        ge=1,
        le=1440,
        description="Access token expiry in minutes",
    )
    websocket_rate_limit: int = Field(
        default=10,
        ge=1,
        description="WebSocket messages per second per client",
    )
    retention_default_max_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Default retention period in days",
    )

    model_config = {"env_file": ".env", "case_sensitive": False, "extra": "ignore"}


settings = Settings()