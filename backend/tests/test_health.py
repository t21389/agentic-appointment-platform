from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.database import get_db_session


class UnavailableSession:
    """Session-like test double that simulates an unavailable database."""

    def execute(self, statement: object) -> None:
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("database password and connection details must stay private"),
        )


def test_liveness_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_checks_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_database_failure_does_not_affect_liveness_or_leak_details(
    client: TestClient,
) -> None:
    def unavailable_session() -> Iterator[UnavailableSession]:
        yield UnavailableSession()

    client.app.dependency_overrides[get_db_session] = unavailable_session

    live_response = client.get("/api/v1/health/live")
    ready_response = client.get("/api/v1/health/ready")

    assert live_response.status_code == 200
    assert live_response.json() == {"status": "ok"}
    assert ready_response.status_code == 503
    assert ready_response.json() == {"detail": "Service not ready"}
    assert "password" not in ready_response.text
    assert "connection details" not in ready_response.text
