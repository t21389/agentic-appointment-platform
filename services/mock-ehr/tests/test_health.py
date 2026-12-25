from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from mock_ehr.core.database import get_db_session


class UnavailableSession:
    """Session-like test double that simulates database failure."""

    def execute(self, statement: object) -> None:
        raise OperationalError(
            str(statement),
            {},
            Exception("database details must remain private"),
        )


def test_application_starts(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200


def test_liveness_endpoint(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_checks_database(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_database_failure_does_not_affect_liveness(client: TestClient) -> None:
    def unavailable_session() -> Iterator[UnavailableSession]:
        yield UnavailableSession()

    client.app.dependency_overrides[get_db_session] = unavailable_session

    live_response = client.get("/health/live")
    ready_response = client.get("/health/ready")

    assert live_response.status_code == 200
    assert ready_response.status_code == 503
    assert ready_response.json() == {"detail": "Service not ready"}
    assert "password" not in ready_response.text
    assert "database details" not in ready_response.text
