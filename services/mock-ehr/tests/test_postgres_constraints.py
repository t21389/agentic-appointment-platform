"""Opt-in PostgreSQL integration checks for database-enforced availability rules."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import Connection, create_engine, func, select, text
from sqlalchemy.exc import DBAPIError

from mock_ehr.core.config import get_settings
from mock_ehr.core.database import build_database_url
from mock_ehr.main import app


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


def test_postgres_concurrent_bookings_reserve_slot_once() -> None:
    """Two independent requests cannot both book the same PostgreSQL Slot."""
    if os.getenv("MOCK_EHR_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip("Set MOCK_EHR_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL checks")

    url = build_database_url(get_settings())
    if url.database != "mock_ehr_dev":
        pytest.fail(
            "PostgreSQL integration tests refuse databases other than mock_ehr_dev"
        )

    from fastapi.testclient import TestClient

    from mock_ehr.models.resources import Appointment, Slot

    engine = create_engine(url, pool_size=5, max_overflow=5)
    slot_fhir_id = "demo-slot-001-01-01"
    keys = [f"pg-concurrency-{uuid4().hex}" for _ in range(2)]
    barrier = Barrier(2)

    def request_body(patient_id: str) -> dict[str, object]:
        return {
            "resourceType": "Appointment",
            "status": "booked",
            "appointmentType": {
                "coding": [
                    {
                        "system": "https://demo-clinic.example/fhir/appointment-type",
                        "code": "GENERAL",
                        "display": "General appointment",
                    }
                ]
            },
            "slot": [{"reference": f"Slot/{slot_fhir_id}"}],
            "participant": [
                {
                    "actor": {"reference": f"Patient/{patient_id}"},
                    "required": "required",
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Practitioner/demo-practitioner-001"},
                    "required": "required",
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Location/demo-location-001"},
                    "required": "required",
                    "status": "accepted",
                },
            ],
        }

    appointment_fhir_ids: list[str] = []
    try:
        with engine.connect() as connection:
            initial_slot_state = connection.execute(
                select(Slot.status, Slot.id).where(Slot.fhir_id == slot_fhir_id)
            ).one()
            existing_appointments = connection.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.slot_id == initial_slot_state.id
                )
            )
        if initial_slot_state.status != "free" or existing_appointments != 0:
            pytest.fail("Concurrency test requires an unused free demo Slot")

        def book(index: int):
            barrier.wait(timeout=10)
            with TestClient(app) as client:
                return client.post(
                    "/fhir/R4/Appointment",
                    headers={"Idempotency-Key": keys[index]},
                    json=request_body(
                        "demo-patient-001" if index == 0 else "demo-patient-002"
                    ),
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(book, (0, 1)))
        appointment_fhir_ids = [
            response.json()["id"]
            for response in responses
            if response.status_code == 201
        ]

        assert sorted(response.status_code for response in responses) == [201, 409]
        with engine.connect() as connection:
            booked_slot_status = connection.scalar(
                select(Slot.status).where(Slot.fhir_id == slot_fhir_id)
            )
            appointment_count = connection.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.slot_id
                    == connection.scalar(
                        select(Slot.id).where(Slot.fhir_id == slot_fhir_id)
                    )
                )
            )
        assert booked_slot_status == "busy"
        assert appointment_count == 1
    finally:
        with engine.begin() as connection:
            if appointment_fhir_ids:
                connection.execute(
                    text("DELETE FROM appointment WHERE fhir_id = ANY(:fhir_ids)"),
                    {"fhir_ids": appointment_fhir_ids},
                )
                connection.execute(
                    text(
                        "DELETE FROM idempotency_record "
                        "WHERE tenant_id='00000000-0000-4000-8000-000000000001' "
                        "AND operation='POST /fhir/R4/Appointment' "
                        "AND key = ANY(:keys)"
                    ),
                    {"keys": keys},
                )
                connection.execute(
                    text("UPDATE slot SET status='free' WHERE fhir_id=:slot_id"),
                    {"slot_id": slot_fhir_id},
                )
        engine.dispose()


def test_postgres_concurrent_same_key_replays_one_booking() -> None:
    """Concurrent identical requests persist only one Appointment."""
    if os.getenv("MOCK_EHR_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip("Set MOCK_EHR_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL checks")

    url = build_database_url(get_settings())
    if url.database != "mock_ehr_dev":
        pytest.fail(
            "PostgreSQL integration tests refuse databases other than mock_ehr_dev"
        )

    from fastapi.testclient import TestClient

    from mock_ehr.models.resources import Appointment, Slot

    engine = create_engine(url, pool_size=5, max_overflow=5)
    slot_fhir_id = "demo-slot-001-01-01"
    key = f"pg-identical-race-{uuid4().hex}"
    barrier = Barrier(2)
    appointment_fhir_ids: list[str] = []
    try:
        with engine.connect() as connection:
            initial_slot_state = connection.execute(
                select(Slot.status, Slot.id).where(Slot.fhir_id == slot_fhir_id)
            ).one()
            existing_count = connection.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.slot_id == initial_slot_state.id
                )
            )
        if initial_slot_state.status != "free" or existing_count != 0:
            pytest.fail("Idempotency race test requires an unused free demo Slot")

        body = {
            "resourceType": "Appointment",
            "status": "booked",
            "appointmentType": {
                "coding": [
                    {
                        "system": "https://demo-clinic.example/fhir/appointment-type",
                        "code": "GENERAL",
                        "display": "General appointment",
                    }
                ]
            },
            "slot": [{"reference": f"Slot/{slot_fhir_id}"}],
            "participant": [
                {
                    "actor": {"reference": "Patient/demo-patient-001"},
                    "required": "required",
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Practitioner/demo-practitioner-001"},
                    "required": "required",
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Location/demo-location-001"},
                    "required": "required",
                    "status": "accepted",
                },
            ],
        }

        def book():
            barrier.wait(timeout=10)
            with TestClient(app) as client:
                return client.post(
                    "/fhir/R4/Appointment",
                    headers={"Idempotency-Key": key},
                    json=body,
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda _: book(), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 201]
        assert responses[0].json() == responses[1].json()
        appointment_fhir_ids = [responses[0].json()["id"]]

        with engine.connect() as connection:
            appointment_count = connection.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.slot_id == initial_slot_state.id
                )
            )
        assert appointment_count == 1
    finally:
        with engine.begin() as connection:
            if appointment_fhir_ids:
                connection.execute(
                    text("DELETE FROM appointment WHERE fhir_id = ANY(:fhir_ids)"),
                    {"fhir_ids": appointment_fhir_ids},
                )
                connection.execute(
                    text(
                        "DELETE FROM idempotency_record WHERE key=:key "
                        "AND operation='POST /fhir/R4/Appointment'"
                    ),
                    {"key": key},
                )
                connection.execute(
                    text("UPDATE slot SET status='free' WHERE fhir_id=:slot_id"),
                    {"slot_id": slot_fhir_id},
                )
        engine.dispose()


def _install_failure_trigger(
    engine,
    *,
    table_name: str,
    condition: str,
    suffix: str,
):
    function_name = f"test_fail_{suffix}"
    trigger_name = f"trg_test_fail_{suffix}"
    with engine.begin() as connection:
        connection.execute(
            text(
                f"CREATE FUNCTION {function_name}() RETURNS trigger AS $$ "
                f"BEGIN IF {condition} THEN "
                "RAISE EXCEPTION 'injected integration failure'; "
                "END IF; RETURN NEW; END; $$ LANGUAGE plpgsql"
            )
        )
        connection.execute(
            text(
                f"CREATE TRIGGER {trigger_name} BEFORE "
                f"{'INSERT' if table_name == 'appointment' else 'UPDATE'} "
                f"ON {table_name} "
                f"FOR EACH ROW EXECUTE FUNCTION {function_name}()"
            )
        )
    return trigger_name, function_name


def _remove_failure_trigger(
    engine,
    trigger_name: str,
    function_name: str,
    table_name: str,
) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(f"DROP TRIGGER IF EXISTS {trigger_name} ON {table_name}")
        )
        connection.execute(text(f"DROP FUNCTION IF EXISTS {function_name}()"))


@pytest.mark.parametrize(
    ("table_name", "condition", "suffix"),
    [
        ("appointment", "NEW.slot_id IS NOT NULL", "appointment_insert"),
        ("slot", "NEW.status = 'busy'", "slot_update"),
    ],
)
def test_postgres_booking_failure_rolls_back_claim_appointment_and_slot(
    table_name: str,
    condition: str,
    suffix: str,
) -> None:
    """Injected PostgreSQL failures leave no idempotency or booking side effects."""
    if os.getenv("MOCK_EHR_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip("Set MOCK_EHR_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL checks")

    url = build_database_url(get_settings())
    if url.database != "mock_ehr_dev":
        pytest.fail(
            "PostgreSQL integration tests refuse databases other than mock_ehr_dev"
        )

    from fastapi.testclient import TestClient

    from mock_ehr.models.resources import Appointment, IdempotencyRecord, Slot

    engine = create_engine(url)
    slot_fhir_id = "demo-slot-001-01-01"
    key = f"pg-rollback-{suffix}-{uuid4().hex}"
    appointment_fhir_id: str | None = None
    with engine.connect() as connection:
        slot_row = connection.execute(
            select(Slot.status, Slot.id).where(Slot.fhir_id == slot_fhir_id)
        ).one()
        initial_appointment_count = connection.scalar(
            select(func.count(Appointment.id)).where(Appointment.slot_id == slot_row.id)
        )
    if slot_row.status != "free" or initial_appointment_count != 0:
        pytest.fail("Rollback test requires an unused free demo Slot")

    trigger_name, function_name = _install_failure_trigger(
        engine,
        table_name=table_name,
        condition=condition,
        suffix=f"{suffix}_{uuid4().hex[:8]}",
    )
    try:
        body = {
            "resourceType": "Appointment",
            "status": "booked",
            "slot": [{"reference": f"Slot/{slot_fhir_id}"}],
            "participant": [
                {
                    "actor": {"reference": "Patient/demo-patient-001"},
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Practitioner/demo-practitioner-001"},
                    "status": "accepted",
                },
                {
                    "actor": {"reference": "Location/demo-location-001"},
                    "status": "accepted",
                },
            ],
        }
        with TestClient(app) as client:
            response = client.post(
                "/fhir/R4/Appointment",
                headers={"Idempotency-Key": key},
                json=body,
            )
        if response.status_code == 201:
            appointment_fhir_id = response.json()["id"]
        assert response.status_code == 503
        assert response.json()["resourceType"] == "OperationOutcome"

        with engine.connect() as connection:
            slot_status = connection.scalar(
                select(Slot.status).where(Slot.fhir_id == slot_fhir_id)
            )
            appointment_count = connection.scalar(
                select(func.count(Appointment.id)).where(
                    Appointment.slot_id
                    == connection.scalar(
                        select(Slot.id).where(Slot.fhir_id == slot_fhir_id)
                    )
                )
            )
            idempotency_count = connection.scalar(
                select(func.count(IdempotencyRecord.id)).where(
                    IdempotencyRecord.key == key
                )
            )
        assert slot_status == "free"
        assert appointment_count == 0
        assert idempotency_count == 0
    finally:
        _remove_failure_trigger(engine, trigger_name, function_name, table_name)
        with engine.begin() as connection:
            if appointment_fhir_id is not None:
                connection.execute(
                    text("DELETE FROM appointment WHERE fhir_id=:fhir_id"),
                    {"fhir_id": appointment_fhir_id},
                )
                connection.execute(
                    text("UPDATE slot SET status='free' WHERE fhir_id=:slot_id"),
                    {"slot_id": slot_fhir_id},
                )
            connection.execute(
                text(
                    "DELETE FROM idempotency_record "
                    "WHERE key=:key AND operation='POST /fhir/R4/Appointment'"
                ),
                {"key": key},
            )

        retry_id: str | None = None
        try:
            with TestClient(app) as client:
                retry = client.post(
                    "/fhir/R4/Appointment",
                    headers={"Idempotency-Key": key},
                    json=body,
                )
            assert retry.status_code == 201
            retry_id = retry.json()["id"]
        finally:
            with engine.begin() as connection:
                if retry_id is not None:
                    connection.execute(
                        text("DELETE FROM appointment WHERE fhir_id=:fhir_id"),
                        {"fhir_id": retry_id},
                    )
                    connection.execute(
                        text(
                            "DELETE FROM idempotency_record "
                            "WHERE key=:key "
                            "AND operation='POST /fhir/R4/Appointment'"
                        ),
                        {"key": key},
                    )
                    connection.execute(
                        text("UPDATE slot SET status='free' WHERE fhir_id=:slot_id"),
                        {"slot_id": slot_fhir_id},
                    )
            engine.dispose()
