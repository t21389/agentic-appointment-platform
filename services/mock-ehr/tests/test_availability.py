from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from mock_ehr.domain.seed import seed_demo_data
from mock_ehr.domain.tenant import DEMO_TENANT_ID
from mock_ehr.models.resources import (
    Practitioner,
    Schedule,
    ScheduleActor,
    Slot,
    Tenant,
)


def test_schedule_read_contains_practitioner_and_location_actors(
    client: TestClient,
) -> None:
    response = client.get("/fhir/R4/Schedule/demo-schedule-001")

    assert response.status_code == 200
    schedule = response.json()
    assert schedule["resourceType"] == "Schedule"
    assert schedule["id"] == "demo-schedule-001"
    assert {actor["reference"] for actor in schedule["actor"]} == {
        "Practitioner/demo-practitioner-001",
        "Location/demo-location-001",
    }
    assert schedule["planningHorizon"]["start"].startswith("2027-01-04")
    assert schedule["serviceType"][0]["coding"][0]["code"] == "administrative"


def test_schedule_search_by_practitioner_and_location(
    client: TestClient,
) -> None:
    practitioner_search = client.get(
        "/fhir/R4/Schedule",
        params={"actor": "Practitioner/demo-practitioner-001"},
    )
    location_search = client.get(
        "/fhir/R4/Schedule",
        params={"actor": "Location/demo-location-001"},
    )

    assert practitioner_search.status_code == 200
    assert practitioner_search.json()["resourceType"] == "Bundle"
    assert practitioner_search.json()["type"] == "searchset"
    assert practitioner_search.json()["total"] == 2
    assert location_search.json()["total"] == 2


def test_schedule_search_supports_absolute_actor_reference(
    client: TestClient,
) -> None:
    response = client.get(
        "/fhir/R4/Schedule",
        params={
            "actor": "https://mock-ehr.example/fhir/R4/Practitioner/demo-practitioner-002"
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] == 2


def test_slot_read_has_correct_fhir_fields(client: TestClient) -> None:
    response = client.get("/fhir/R4/Slot/demo-slot-001-01-01")

    assert response.status_code == 200
    slot = response.json()
    assert slot["resourceType"] == "Slot"
    assert slot["schedule"]["reference"] == "Schedule/demo-schedule-001"
    assert slot["status"] == "free"
    assert slot["start"] < slot["end"]
    assert isinstance(slot["appointmentType"], list)
    assert slot["appointmentType"][0]["coding"][0]["code"] == "GENERAL"


def test_slot_search_by_schedule_and_status(client: TestClient) -> None:
    schedule_search = client.get(
        "/fhir/R4/Slot",
        params={"schedule": "Schedule/demo-schedule-001"},
    )
    status_search = client.get("/fhir/R4/Slot?status=busy-unavailable")
    combined_search = client.get(
        "/fhir/R4/Slot",
        params={
            "schedule": "Schedule/demo-schedule-001",
            "status": "free",
        },
    )

    assert schedule_search.status_code == 200
    assert schedule_search.json()["resourceType"] == "Bundle"
    assert schedule_search.json()["type"] == "searchset"
    assert schedule_search.json()["total"] == 9
    assert status_search.json()["total"] == 8
    assert combined_search.json()["total"] == 5
    assert all(
        entry["resource"]["status"] == "free"
        for entry in combined_search.json()["entry"]
    )


def test_slot_status_or_search(client: TestClient) -> None:
    response = client.get("/fhir/R4/Slot?status=free,busy-tentative")

    assert response.status_code == 200
    assert response.json()["total"] == 28


def test_missing_schedule_and_slot_return_operation_outcome(
    client: TestClient,
) -> None:
    schedule_response = client.get("/fhir/R4/Schedule/no-such-schedule")
    slot_response = client.get("/fhir/R4/Slot/no-such-slot")

    assert schedule_response.status_code == 404
    assert slot_response.status_code == 404
    assert schedule_response.json()["resourceType"] == "OperationOutcome"
    assert slot_response.json()["issue"][0]["code"] == "not-found"


def test_invalid_reference_or_status_returns_operation_outcome(
    client: TestClient,
) -> None:
    actor_response = client.get("/fhir/R4/Schedule?actor=Patient/demo-patient-001")
    schedule_response = client.get("/fhir/R4/Slot?schedule=Slot/demo-slot-001")
    status_response = client.get("/fhir/R4/Slot?status=available")

    assert actor_response.status_code == 400
    assert schedule_response.status_code == 400
    assert status_response.status_code == 400
    assert actor_response.json()["resourceType"] == "OperationOutcome"
    assert status_response.json()["resourceType"] == "OperationOutcome"


def test_other_tenant_schedule_and_slot_ids_are_hidden(
    client: TestClient,
    test_session_factory,
) -> None:
    other_tenant_id = UUID("00000000-0000-4000-8000-000000000099")
    schedule_id = UUID("00000000-0000-4000-8000-000000000991")
    slot_id = UUID("00000000-0000-4000-8000-000000000992")
    start_at = datetime(2027, 2, 1, 9, tzinfo=UTC)

    with test_session_factory() as session:
        session.add(Tenant(id=other_tenant_id, slug="hidden-clinic"))
        session.flush()
        session.add(
            Schedule(
                id=schedule_id,
                fhir_id="hidden-schedule-001",
                tenant_id=other_tenant_id,
                active=True,
                planning_start=start_at,
                planning_end=start_at + timedelta(days=1),
            )
        )
        session.flush()
        session.add(
            Slot(
                id=slot_id,
                fhir_id="hidden-slot-001",
                tenant_id=other_tenant_id,
                schedule_id=schedule_id,
                status="free",
                start_at=start_at,
                end_at=start_at + timedelta(minutes=30),
            )
        )
        session.commit()

    schedule_response = client.get("/fhir/R4/Schedule/hidden-schedule-001")
    slot_response = client.get("/fhir/R4/Slot/hidden-slot-001")

    assert schedule_response.status_code == 404
    assert slot_response.status_code == 404


def test_slot_constraints_reject_invalid_time_and_schedule_reference(
    test_session_factory,
) -> None:
    start_at = datetime(2027, 2, 1, 9, tzinfo=UTC)
    with test_session_factory() as session:
        seed_demo_data(session)
        schedule = session.scalar(
            select(Schedule).where(Schedule.fhir_id == "demo-schedule-001")
        )
        assert schedule is not None

        invalid_range = Slot(
            id=UUID("00000000-0000-4000-8000-000000000993"),
            fhir_id="invalid-time-slot",
            tenant_id=DEMO_TENANT_ID,
            schedule_id=schedule.id,
            status="free",
            start_at=start_at,
            end_at=start_at,
        )
        session.add(invalid_range)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        invalid_schedule = Slot(
            id=UUID("00000000-0000-4000-8000-000000000994"),
            fhir_id="invalid-schedule-slot",
            tenant_id=DEMO_TENANT_ID,
            schedule_id=UUID("00000000-0000-4000-8000-000000000995"),
            status="free",
            start_at=start_at,
            end_at=start_at + timedelta(minutes=30),
        )
        session.add(invalid_schedule)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_actor_foreign_key_rejects_cross_tenant_reference(
    test_session_factory,
) -> None:
    other_tenant_id = UUID("00000000-0000-4000-8000-000000000096")
    other_practitioner_id = UUID("00000000-0000-4000-8000-000000000997")

    with test_session_factory() as session:
        seed_demo_data(session)
        session.add(Tenant(id=other_tenant_id, slug="actor-tenant"))
        session.flush()
        session.add(
            Practitioner(
                id=other_practitioner_id,
                fhir_id="other-practitioner",
                tenant_id=other_tenant_id,
                identifier_system="https://other.example/practitioner",
                identifier_value="PR-OTHER",
                active=True,
                given_name="Synthetic",
                family_name="Provider",
            )
        )
        session.flush()
        schedule = session.scalar(
            select(Schedule).where(Schedule.fhir_id == "demo-schedule-001")
        )
        assert schedule is not None
        session.add(
            ScheduleActor(
                id=UUID("00000000-0000-4000-8000-000000000996"),
                tenant_id=DEMO_TENANT_ID,
                schedule_id=schedule.id,
                actor_order=99,
                practitioner_id=other_practitioner_id,
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
