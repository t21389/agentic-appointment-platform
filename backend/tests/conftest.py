from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import model_registry  # noqa: F401  (registers ORM models)
from app.core.database import Base, get_db_session
from app.main import app
from app.core.config import get_settings


@pytest.fixture
def test_engine() -> Iterator[Engine]:
    """Create an isolated in-memory SQLite database for API tests."""
    engine = create_engine(
        get_settings().test_database_url.get_secret_value(),
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def test_session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the isolated test database."""
    return sessionmaker(
        bind=test_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


@pytest.fixture
def domain_engine() -> Iterator[Engine]:
    """In-memory SQLite database with the full domain schema created.

    SQLite does not enforce foreign keys (including the composite foreign
    keys used for tenant/clinic consistency) unless explicitly enabled per
    connection, so a ``PRAGMA foreign_keys=ON`` listener is attached.
    """
    engine = create_engine(
        get_settings().test_database_url.get_secret_value(),
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def domain_session(domain_engine: Engine) -> Iterator[Session]:
    """Session bound to the in-memory domain schema database."""
    factory = sessionmaker(
        bind=domain_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )
    with factory() as session:
        yield session


@pytest.fixture
def client(test_session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """Provide a client whose database dependency uses the test database."""

    def override_get_db_session() -> Iterator[Session]:
        with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
