from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from mock_ehr.domain.seed import seed_demo_data
from mock_ehr.models.resources import Appointment, Patient, Schedule, Slot, Tenant


def appointment_request(
    *,
    patient: str = "demo-patient-001",
    practitioner: str = "demo-practitioner-001",
    location: str = "demo-location-001",
    slot: str = "demo-slot-001-01-01",
    appointment_type: str = "GENERAL",
    comment: str = "Synthetic local booking",
) -> dict[str, object]:
    return {
        "resourceType": "Appointment",
        "status": "booked",
        "appointmentType": {
            "coding": [
                {
                    "system": "https://demo-clinic.example/fhir/appointment-type",
                    "code": appointment_type,
                    "display": "General appointment",
                }
            ]
        },
        "slot": [{"reference": f"Slot/{slot}"}],
        "participant": [
            {
                "actor": {"reference": f"Patient/{patient}"},
                "required": "required",
                "status": "accepted",
            },
            {
                "actor": {"reference": f"Practitioner/{practitioner}"},
                "required": "required",
                "status": "accepted",
            },
            {
                "actor": {"reference": f"Location/{location}"},
                "required": "required",
                "status": "accepted",
            },
        ],
        "comment": comment,
    }


def test_successful_booking_and_authoritative_slot_times(client: TestClient) -> None:
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "create-demo-booking-001"},
        json=appointment_request(),
    )

    assert response.status_code == 201
    appointment = response.json()
    assert appointment["resourceType"] == "Appointment"
    assert appointment["status"] == "booked"
    assert appointment["slot"] == [{"reference": "Slot/demo-slot-001-01-01"}]
    assert appointment["start"] == "2027-01-04T09:00:00Z"
    assert appointment["end"] == "2027-01-04T09:30:00Z"
    assert appointment["minutesDuration"] == 30
    assert response.headers["location"] == f"/fhir/R4/Appointment/{appointment['id']}"

    slot_response = client.get("/fhir/R4/Slot/demo-slot-001-01-01")
    assert slot_response.json()["status"] == "busy"


def test_appointment_read(client: TestClient) -> None:
    created = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "read-after-create-001"},
        json=appointment_request(),
    )
    read = client.get(f"/fhir/R4/Appointment/{created.json()['id']}")

    assert created.status_code == 201
    assert read.status_code == 200
    assert read.json() == created.json()


def test_proposed_request_is_finalized_as_booked(client: TestClient) -> None:
    body = appointment_request()
    body["status"] = "proposed"
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "proposed-finalized-booked-001"},
        json=body,
    )

    assert response.status_code == 201
    assert response.json()["status"] == "booked"


def test_successful_idempotent_replay_returns_same_result(client: TestClient) -> None:
    headers = {"Idempotency-Key": "same-key-same-booking-001"}
    body = appointment_request()

    first = client.post("/fhir/R4/Appointment", headers=headers, json=body)
    replay = client.post("/fhir/R4/Appointment", headers=headers, json=body)

    assert first.status_code == 201
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert replay.headers["idempotency-replayed"] == "true"


def test_same_idempotency_key_with_different_payload_returns_409(
    client: TestClient,
) -> None:
    headers = {"Idempotency-Key": "same-key-different-body-001"}
    first = client.post(
        "/fhir/R4/Appointment", headers=headers, json=appointment_request()
    )
    different = client.post(
        "/fhir/R4/Appointment",
        headers=headers,
        json=appointment_request(comment="Different request"),
    )

    assert first.status_code == 201
    assert different.status_code == 409
    assert different.json()["resourceType"] == "OperationOutcome"


def test_second_patient_cannot_book_busy_slot(client: TestClient) -> None:
    first = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "first-slot-holder-001"},
        json=appointment_request(),
    )
    second = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "second-slot-holder-001"},
        json=appointment_request(patient="demo-patient-002"),
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["resourceType"] == "OperationOutcome"


def test_invalid_references_and_tenant_guessed_ids_are_not_found(
    client: TestClient,
) -> None:
    invalid_requests = (
        appointment_request(patient="unknown-patient"),
        appointment_request(practitioner="unknown-practitioner"),
        appointment_request(location="unknown-location"),
        appointment_request(slot="unknown-slot"),
        appointment_request(patient="hidden-tenant-patient"),
    )
    for index, body in enumerate(invalid_requests):
        response = client.post(
            "/fhir/R4/Appointment",
            headers={"Idempotency-Key": f"bad-reference-{index}"},
            json=body,
        )
        assert response.status_code == 404
        assert response.json()["resourceType"] == "OperationOutcome"
        assert "not found" not in response.text.lower()


def test_existing_cross_tenant_patient_reference_is_hidden(
    client: TestClient,
    test_session_factory,
) -> None:
    other_tenant_id = UUID("00000000-0000-4000-8000-000000000098")
    with test_session_factory() as session:
        session.add(Tenant(id=other_tenant_id, slug="appointment-hidden-tenant"))
        session.flush()
        session.add(
            Patient(
                id=UUID("00000000-0000-4000-8000-000000000997"),
                fhir_id="hidden-tenant-patient",
                tenant_id=other_tenant_id,
                identifier_system="https://hidden.example/patient",
                identifier_value="H-001",
                active=True,
                given_name="Synthetic",
                family_name="Hidden",
                gender="unknown",
            )
        )
        session.commit()

    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "cross-tenant-patient-001"},
        json=appointment_request(patient="hidden-tenant-patient"),
    )

    assert response.status_code == 404
    assert response.json()["resourceType"] == "OperationOutcome"
    assert "hidden" not in response.text.lower()


def test_inactive_schedule_rejects_booking(
    client: TestClient,
    test_session_factory,
) -> None:
    with test_session_factory() as session:
        seed_demo_data(session)
        schedule = session.scalar(
            select(Schedule).where(Schedule.fhir_id == "demo-schedule-001")
        )
        assert schedule is not None
        schedule.active = False
        session.commit()

    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "inactive-schedule-booking-001"},
        json=appointment_request(),
    )

    assert response.status_code == 409
    assert response.json()["resourceType"] == "OperationOutcome"


def test_practitioner_must_be_schedule_actor(client: TestClient) -> None:
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "wrong-schedule-actor-001"},
        json=appointment_request(practitioner="demo-practitioner-002"),
    )

    assert response.status_code == 422
    assert response.json()["resourceType"] == "OperationOutcome"


def test_client_times_and_duration_must_match_slot(client: TestClient) -> None:
    body = appointment_request()
    body["start"] = "2027-01-04T10:00:00Z"
    body["end"] = "2027-01-04T10:30:00Z"

    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "mismatched-times-001"},
        json=body,
    )

    assert response.status_code == 409
    assert response.json()["resourceType"] == "OperationOutcome"


def test_unsupported_appointment_type_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "unsupported-type-001"},
        json=appointment_request(appointment_type="UNSUPPORTED"),
    )

    assert response.status_code == 422
    assert response.json()["resourceType"] == "OperationOutcome"


def test_malformed_appointment_returns_operation_outcome(client: TestClient) -> None:
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "malformed-appointment-001"},
        json={"resourceType": "Patient"},
    )

    assert response.status_code == 400
    assert response.json()["resourceType"] == "OperationOutcome"


def test_external_absolute_resource_reference_is_rejected(client: TestClient) -> None:
    body = appointment_request()
    body["participant"][0]["actor"]["reference"] = (
        "https://other-ehr.example/fhir/R4/Patient/demo-patient-001"
    )
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "external-absolute-reference-001"},
        json=body,
    )

    assert response.status_code == 400
    assert response.json()["resourceType"] == "OperationOutcome"


def test_successful_booking_has_one_persisted_appointment_and_busy_slot(
    client: TestClient,
    test_session_factory,
) -> None:
    response = client.post(
        "/fhir/R4/Appointment",
        headers={"Idempotency-Key": "atomic-booking-001"},
        json=appointment_request(),
    )
    with test_session_factory() as session:
        seed_demo_data(session)
        appointments = list(session.scalars(select(Appointment)).all())
        slot = session.scalar(select(Slot).where(Slot.fhir_id == "demo-slot-001-01-01"))

    assert response.status_code == 201
    assert len(appointments) == 1
    assert slot is not None and slot.status == "busy"


def test_failed_validation_is_replayed_and_does_not_reserve_slot(
    client: TestClient,
) -> None:
    headers = {"Idempotency-Key": "failed-validation-retry-001"}
    invalid = appointment_request(appointment_type="UNSUPPORTED")
    first = client.post("/fhir/R4/Appointment", headers=headers, json=invalid)
    retry = client.post("/fhir/R4/Appointment", headers=headers, json=invalid)

    assert first.status_code == 422
    assert retry.status_code == 422
    assert retry.json() == first.json()
    assert retry.headers["idempotency-replayed"] == "true"
    assert client.get("/fhir/R4/Slot/demo-slot-001-01-01").json()["status"] == "free"
