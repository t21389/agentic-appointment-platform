# Mock EHR FHIR R4 Simulator

This is the independent Milestone 1 foundation for a synthetic, external EHR simulator.
It is not Epic software and does not claim full FHIR or Epic compatibility.

## Scope

Milestone 1 provides:

- An independent FastAPI application.
- Independent PostgreSQL SQLAlchemy and Alembic configuration.
- Liveness and database readiness endpoints.
- A limited FHIR R4 `CapabilityStatement` metadata endpoint.
- A separate `mock_ehr_dev` PostgreSQL database.

Booking, cancellation, authentication, and FHIR resource persistence are not implemented yet.

## Local startup

From the repository root:

```bash
cp services/mock-ehr/.env.example services/mock-ehr/.env

docker compose --env-file backend/.env --profile local-db up -d --wait postgres

docker compose exec postgres psql -U appointment_app -d postgres \
  -c "CREATE DATABASE mock_ehr_dev;"

cd services/mock-ehr
uv sync --dev
uv run alembic upgrade head
uv run mock-ehr
```

The service listens on `http://localhost:8081`.

In Docker Compose:

```bash
docker compose --env-file backend/.env --profile local-db up -d --build mock-ehr
```

## Endpoints

- `GET /health/live`
- `GET /health/ready`
- `GET /fhir/R4/metadata`
- `GET /docs`

## Database safety

Development configuration must resolve to `mock_ehr_dev`. The application prints only the resolved host and database name and refuses other development database targets. It never drops or truncates databases.

Tests use isolated in-memory SQLite fixtures and do not use the main or legacy databases.

## Tests

```bash
cd services/mock-ehr
uv sync --dev
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```
