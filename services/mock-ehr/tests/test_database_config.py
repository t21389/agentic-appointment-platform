from sqlalchemy.engine import make_url

from mock_ehr.core.config import Settings
from mock_ehr.core.database import (
    UnsafeDatabaseTargetError,
    build_database_url,
    resolved_database_target,
    validate_database_target,
)


def test_development_database_name_is_isolated() -> None:
    settings = Settings(
        _env_file=None,
        environment="development",
        database_host="localhost",
        database_port=5432,
        database_name="mock_ehr_dev",
        database_username="appointment_app",
        database_password="local_dev_only",
    )

    host, database_name = resolved_database_target(settings)

    assert host == "localhost"
    assert database_name == "mock_ehr_dev"


def test_database_url_does_not_reference_main_database() -> None:
    settings = Settings(
        _env_file=None,
        environment="development",
        database_url="postgresql+psycopg://appointment_app:local_dev_only@localhost:5432/mock_ehr_dev",
    )

    url = build_database_url(settings)

    assert url.database == "mock_ehr_dev"
    assert url.database != "appointment_platform_dev"
    assert url.database != "master"


def test_development_database_target_is_rejected_when_wrong() -> None:
    settings = Settings(
        _env_file=None,
        environment="development",
        database_name="appointment_platform_dev",
    )

    try:
        validate_database_target(settings)
    except UnsafeDatabaseTargetError:
        pass
    else:
        raise AssertionError("Wrong development database target was accepted")


def test_test_database_setting_isolated_sqlite() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        test_database_url="sqlite+pysqlite:///:memory:",
    )

    url = make_url(settings.test_database_url.get_secret_value())

    assert url.drivername == "sqlite+pysqlite"
    assert url.database == ":memory:"
