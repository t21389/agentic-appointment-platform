from collections.abc import Generator

from pydantic import SecretStr
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core import database
from app.core.config import Settings


class TrackingSession(Session):
    """Session subclass recording whether dependency cleanup occurred."""

    closed_by_test: bool = False

    def close(self) -> None:
        self.closed_by_test = True
        super().close()


def test_database_session_dependency_closes_session(
    test_engine: Engine,
    monkeypatch,
) -> None:
    factory = sessionmaker(bind=test_engine, class_=TrackingSession)
    monkeypatch.setattr(database, "SessionFactory", factory)

    session_generator: Generator[Session] = database.get_db_session()
    session = next(session_generator)

    assert isinstance(session, TrackingSession)
    assert not session.closed_by_test

    session_generator.close()

    assert session.closed_by_test


def test_database_url_uses_psycopg_and_escapes_password() -> None:
    settings = Settings(
        _env_file=None,
        database_url=None,
        database_host="localhost",
        database_port=5433,
        database_name="appointments",
        database_username="test_user",
        database_password=SecretStr("p@ss/w!"),
    )

    url = database.build_database_url(settings)

    assert url.drivername == "postgresql+psycopg"
    assert url.port == 5433
    assert url.database == "appointments"
    assert url.password == "p@ss/w!"
    assert "p%40ss%2Fw%21" in url.render_as_string(hide_password=False)
