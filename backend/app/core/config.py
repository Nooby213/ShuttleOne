from enum import StrEnum
from functools import lru_cache
from typing import Any, Self

from pydantic import Field, PostgresDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    # A server that only the owner can sign in to. The web server checks the password, and the API
    # listens inside the container only. See docs/adr/017-private-hosting.md.
    PRIVATE = "private"
    STAGING = "staging"
    PRODUCTION = "production"


class DataMode(StrEnum):
    DEMO = "demo"
    LIVE = "live"


class Settings(BaseSettings):
    """Runtime settings. Every value comes from a SHUTTLEONE_* environment variable."""

    model_config = SettingsConfigDict(
        env_prefix="SHUTTLEONE_", env_file=("../.env", ".env"), extra="ignore"
    )

    environment: Environment = Environment.LOCAL
    data_mode: DataMode = DataMode.DEMO
    database_url: PostgresDsn
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    cors_origins: list[str] = []
    # Management without roles, for one owner. Real roles arrive with M3-B.
    local_admin: bool = False

    @property
    def owner_only(self) -> bool:
        """Nobody but the owner can see this server, so sources for personal use are allowed."""
        return self.environment in (Environment.LOCAL, Environment.TEST, Environment.PRIVATE)

    @field_validator("database_url", mode="before")
    @classmethod
    def name_the_driver(cls, value: Any) -> Any:
        """Hosted databases hand out `postgresql://` addresses, which do not name a driver."""
        if isinstance(value, str) and value.startswith(("postgres://", "postgresql://")):
            return "postgresql+psycopg://" + value.split("://", 1)[1]
        return value

    @model_validator(mode="after")
    def forbid_demo_in_production(self) -> Self:
        if self.environment is Environment.PRODUCTION and self.data_mode is DataMode.DEMO:
            raise ValueError("synthetic demo data must not be served in production")
        return self

    @model_validator(mode="after")
    def keep_admin_private(self) -> Self:
        if self.local_admin and not self.owner_only:
            raise ValueError("local_admin has no roles, so it only works where nobody else can go")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
