from fastapi.testclient import TestClient


def test_root_returns_api_identity(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Agentic Appointment Platform API",
        "version": "v1",
        "status": "ok",
    }
