from fastapi.testclient import TestClient


def test_metadata_endpoint(client: TestClient) -> None:
    response = client.get("/fhir/R4/metadata")

    assert response.status_code == 200


def test_capability_statement_fields(client: TestClient) -> None:
    statement = client.get("/fhir/R4/metadata").json()

    assert statement["resourceType"] == "CapabilityStatement"
    assert statement["status"] == "active"
    assert statement["kind"] == "instance"
    assert statement["fhirVersion"] == "4.0.1"
    assert statement["format"] == ["json"]

    rest = statement["rest"]
    assert len(rest) == 1
    assert rest[0]["mode"] == "server"

    resource_types = {resource["type"] for resource in rest[0]["resource"]}
    assert resource_types == {
        "Patient",
        "Practitioner",
        "Organization",
        "Location",
        "Schedule",
        "Slot",
        "Appointment",
    }

    schedule_searches = next(
        resource["searchParam"]
        for resource in rest[0]["resource"]
        if resource["type"] == "Schedule"
    )
    slot_searches = next(
        resource["searchParam"]
        for resource in rest[0]["resource"]
        if resource["type"] == "Slot"
    )
    assert {parameter["name"] for parameter in schedule_searches} == {"actor"}
    assert {parameter["name"] for parameter in slot_searches} == {
        "schedule",
        "status",
    }
    assert schedule_searches[0]["type"] == "reference"
    assert schedule_searches[0]["target"] == ["Practitioner", "Location"]
    assert {parameter["name"]: parameter["type"] for parameter in slot_searches} == {
        "schedule": "reference",
        "status": "token",
    }
    schedule_parameter = next(
        parameter for parameter in slot_searches if parameter["name"] == "schedule"
    )
    assert schedule_parameter["target"] == ["Schedule"]
    appointment_interactions = next(
        resource["interaction"]
        for resource in rest[0]["resource"]
        if resource["type"] == "Appointment"
    )
    assert {item["code"] for item in appointment_interactions} == {"read", "create"}
