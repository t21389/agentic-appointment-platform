"""Synchronous SQLAlchemy engine, sessions, and ORM base."""

from collections.abc import Generator

from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


def build_database_url(settings: Settings) -> URL:
    """Build a psycopg URL from settings without exposing its password."""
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


class Base(DeclarativeBase):
    """Base class for future SQLAlchemy ORM models."""


engine: Engine = create_engine(
    build_database_url(get_settings()),
    pool_pre_ping=True,
)

SessionFactory = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)


def get_db_session() -> Generator[Session]:
    """Yield a session and always close it when the request completes."""
    with SessionFactory() as session:
        yield session
