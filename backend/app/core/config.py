from enum import StrEnum
from functools import lru_cache
from typing import Self

from pydantic import Field, PostgresDsn, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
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

    @model_validator(mode="after")
    def forbid_demo_in_production(self) -> Self:
        if self.environment is Environment.PRODUCTION and self.data_mode is DataMode.DEMO:
            raise ValueError("synthetic demo data must not be served in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
