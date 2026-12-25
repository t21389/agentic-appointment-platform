"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated settings for the FastAPI application."""

    app_name: str = "Agentic Appointment Platform API"
    app_version: str = "0.1.0"
    app_description: str = (
        "Versioned API foundation for the Agentic Appointment Platform."
    )
    environment: str = "development"
    database_url: SecretStr | None = None
    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "appointment_platform"
    database_username: str | None = None
    database_password: SecretStr = SecretStr("")
    test_database_url: SecretStr = SecretStr("sqlite+pysqlite:///:memory:")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()
