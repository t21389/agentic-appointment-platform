"""Independent synchronous SQLAlchemy database configuration for the Mock EHR."""

from collections.abc import Generator

from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from mock_ehr.core.config import Settings, get_settings


class UnsafeDatabaseTargetError(RuntimeError):
    """Raised when development settings do not target the required Mock EHR database."""


def build_database_url(settings: Settings) -> URL:
    """Build the independent Mock EHR PostgreSQL or test URL."""
    if settings.database_url and settings.database_url.get_secret_value():
        url = make_url(settings.database_url.get_secret_value())
        if url.drivername == "postgresql":
            url = url.set(drivername="postgresql+psycopg")
        return url

    password = settings.database_password.get_secret_value()
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_username,
        password=password or None,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
    )


def resolved_database_target(settings: Settings) -> tuple[str, str]:
    """Return the resolved host and database name without exposing credentials."""
    url = build_database_url(settings)
    return url.host or "unknown", url.database or "unknown"


def validate_database_target(settings: Settings) -> None:
    """Print and validate the development database target before startup/migration."""
    host, database_name = resolved_database_target(settings)
    print(f"Mock EHR database target: host={host} database={database_name}")

    if (
        settings.environment.lower() == "development"
        and database_name != "mock_ehr_dev"
    ):
        raise UnsafeDatabaseTargetError(
            "Development Mock EHR database must be named mock_ehr_dev"
        )


class Base(DeclarativeBase):
    """Independent SQLAlchemy declarative base for Mock EHR models."""


settings = get_settings()
validate_database_target(settings)
engine: Engine = create_engine(build_database_url(settings), pool_pre_ping=True)

SessionFactory = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)


def get_db_session() -> Generator[Session]:
    """Yield a request-scoped Mock EHR database session."""
    with SessionFactory() as session:
        yield session
