from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from mock_ehr.domain.seed import seed_demo_data
from mock_ehr.models.resources import Patient, Schedule, Slot, Tenant


def test_patient_search_returns_searchset_bundle(client: TestClient) -> None:
    response = client.get("/fhir/R4/Patient?identifier=P-001")

    assert response.status_code == 200
    bundle = response.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "searchset"
    assert bundle["total"] == 1
    assert bundle["entry"][0]["resource"]["resourceType"] == "Patient"


def test_patient_retrieval(client: TestClient) -> None:
    response = client.get("/fhir/R4/Patient/demo-patient-001")

    assert response.status_code == 200
    patient = response.json()
    assert patient["resourceType"] == "Patient"
    assert patient["id"] == "demo-patient-001"
    assert patient["identifier"][0]["value"] == "P-001"


def test_practitioner_search_and_retrieval(client: TestClient) -> None:
    search = client.get("/fhir/R4/Practitioner")
    detail = client.get("/fhir/R4/Practitioner/demo-practitioner-001")

    assert search.status_code == 200
    assert search.json()["resourceType"] == "Bundle"
    assert search.json()["total"] == 2
    assert detail.status_code == 200
    assert detail.json()["resourceType"] == "Practitioner"


def test_organization_retrieval(client: TestClient) -> None:
    response = client.get("/fhir/R4/Organization/demo-clinic-001")

    assert response.status_code == 200
    organization = response.json()
    assert organization["resourceType"] == "Organization"
    assert organization["name"] == "Demo Clinic"


def test_location_search_and_retrieval(client: TestClient) -> None:
    search = client.get("/fhir/R4/Location?status=active")
    detail = client.get("/fhir/R4/Location/demo-location-001")

    assert search.status_code == 200
    assert search.json()["resourceType"] == "Bundle"
    assert search.json()["total"] == 2
    assert detail.status_code == 200
    assert detail.json()["resourceType"] == "Location"
    assert (
        detail.json()["managingOrganization"]["reference"]
        == "Organization/demo-clinic-001"
    )


def test_missing_resource_returns_operation_outcome(client: TestClient) -> None:
    response = client.get("/fhir/R4/Patient/does-not-exist")

    assert response.status_code == 404
    outcome = response.json()
    assert outcome["resourceType"] == "OperationOutcome"
    assert outcome["issue"][0]["severity"] == "error"


def test_invalid_location_status_returns_operation_outcome(client: TestClient) -> None:
    response = client.get("/fhir/R4/Location?status=retired")

    assert response.status_code == 400
    assert response.json()["resourceType"] == "OperationOutcome"


def test_seed_is_idempotent(test_session_factory) -> None:
    with test_session_factory() as session:
        first = seed_demo_data(session)
        second = seed_demo_data(session)

        patient_count = len(session.scalars(select(Patient)).all())
        schedule_count = len(session.scalars(select(Schedule)).all())
        slot_count = len(session.scalars(select(Slot)).all())

        assert first["patients"] == 3
        assert second["patients"] == 3
        assert patient_count == 3
        assert first["schedules"] == second["schedules"] == schedule_count == 4
        assert first["slots"] == second["slots"] == slot_count == 36


def test_resource_with_same_fhir_id_in_other_tenant_is_isolated(
    client: TestClient,
    test_session_factory,
) -> None:
    other_tenant_id = UUID("00000000-0000-4000-8000-000000000099")

    with test_session_factory() as session:
        session.add(Tenant(id=other_tenant_id, slug="other-clinic"))
        session.flush()
        session.add(
            Patient(
                id=UUID("00000000-0000-4000-8000-000000000998"),
                fhir_id="demo-patient-001",
                tenant_id=other_tenant_id,
                identifier_system="https://other.example/patient",
                identifier_value="P-OTHER",
                active=True,
                given_name="Other",
                family_name="Tenant",
                gender="unknown",
                birth_date="2000-01-01",
            )
        )
        session.commit()

    response = client.get("/fhir/R4/Patient/demo-patient-001")

    assert response.status_code == 200
    assert response.json()["identifier"][0]["value"] == "P-001"
