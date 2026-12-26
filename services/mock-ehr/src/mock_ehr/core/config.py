"""Independent Mock EHR configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated settings for the independent Mock EHR service."""

    app_name: str = "Mock EHR FHIR R4 Simulator"
    app_version: str = "0.1.0"
    app_description: str = (
        "A local synthetic FHIR R4 scheduling simulator, not an Epic implementation."
    )
    environment: str = "development"
    database_url: SecretStr | None = None
    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "mock_ehr_dev"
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
    """Return cached Mock EHR settings."""
    return Settings()
