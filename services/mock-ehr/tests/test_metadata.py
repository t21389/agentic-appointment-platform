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
    assert rest[0]["resource"] == []
