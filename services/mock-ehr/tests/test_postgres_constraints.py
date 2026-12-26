"""Opt-in PostgreSQL integration checks for database-enforced availability rules."""

import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from mock_ehr.core.config import get_settings
from mock_ehr.core.database import build_database_url


@pytest.fixture
def postgres_connection() -> Iterator[Connection]:
    """Connect only to mock_ehr_dev when explicitly opting into PostgreSQL tests."""
    if os.getenv("MOCK_EHR_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip("Set MOCK_EHR_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL checks")

    url = build_database_url(get_settings())
    if url.database != "mock_ehr_dev":
        pytest.fail(
            "PostgreSQL integration tests refuse databases other than mock_ehr_dev"
        )

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                yield connection
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _demo_schedule_id(connection: Connection) -> str:
    return str(
        connection.scalar(
            text("SELECT id FROM schedule WHERE fhir_id = 'demo-schedule-001'")
        )
    )


def test_postgres_rejects_invalid_slot_time_range(
    postgres_connection: Connection,
) -> None:
    schedule_id = _demo_schedule_id(postgres_connection)
    timestamp = "2027-02-01T09:00:00+00:00"

    with pytest.raises(DBAPIError):
        with postgres_connection.begin_nested():
            postgres_connection.execute(
                text(
                    "INSERT INTO slot "
                    "(id, fhir_id, tenant_id, schedule_id, status, start_at, end_at) "
                    "VALUES (:id, :fhir_id, :tenant_id, :schedule_id, 'free', "
                    ":start_at, :end_at)"
                ),
                {
                    "id": uuid4(),
                    "fhir_id": f"pg-invalid-range-{uuid4().hex}",
                    "tenant_id": "00000000-0000-4000-8000-000000000001",
                    "schedule_id": schedule_id,
                    "start_at": timestamp,
                    "end_at": timestamp,
                },
            )


def test_postgres_rejects_cross_tenant_schedule_reference(
    postgres_connection: Connection,
) -> None:
    schedule_id = _demo_schedule_id(postgres_connection)

    with pytest.raises(DBAPIError):
        with postgres_connection.begin_nested():
            postgres_connection.execute(
                text(
                    "INSERT INTO slot "
                    "(id, fhir_id, tenant_id, schedule_id, status, start_at, end_at) "
                    "VALUES (:id, :fhir_id, :tenant_id, :schedule_id, 'free', "
                    "'2027-02-01T09:00:00Z', '2027-02-01T09:30:00Z')"
                ),
                {
                    "id": uuid4(),
                    "fhir_id": f"pg-cross-tenant-{uuid4().hex}",
                    "tenant_id": uuid4(),
                    "schedule_id": schedule_id,
                },
            )
