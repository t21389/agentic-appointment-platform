# Mock EHR FHIR R4 Simulator

This is an independent synthetic external-EHR simulator. It is not Epic software and does not claim full FHIR or Epic compatibility.

## Scope

Milestones 1, 2A, 2B, and 3 provide:

- An independent FastAPI application.
- Independent PostgreSQL SQLAlchemy and Alembic configuration.
- Liveness and database readiness endpoints.
- A FHIR R4 `CapabilityStatement` metadata endpoint.
- A separate `mock_ehr_dev` PostgreSQL database.
- Tenant-scoped read/search APIs and synthetic seed data for Patient, Practitioner, Organization, Location, Schedule, and Slot.
- Transactional Appointment creation and tenant-scoped Appointment retrieval.

Cancellation, OAuth, and production authorization are not implemented. Appointment creation is enabled only for the fixed local demo tenant and synthetic fixtures.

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
uv run mock-ehr-seed
uv run mock-ehr
```

The service listens on `http://localhost:8081`.

For the Docker Compose API process, first run the migration and seed commands above against `mock_ehr_dev`, then start the service:

```bash
docker compose --env-file backend/.env --profile local-db up -d --build mock-ehr
```

## Endpoints

- `GET /health/live`
- `GET /health/ready`
- `GET /fhir/R4/metadata`
- `GET /fhir/R4/Patient/{id}`
- `GET /fhir/R4/Patient?identifier=P-001`
- `GET /fhir/R4/Practitioner/{id}`
- `GET /fhir/R4/Practitioner`
- `GET /fhir/R4/Organization/{id}`
- `GET /fhir/R4/Location/{id}`
- `GET /fhir/R4/Location?status=active`
- `GET /fhir/R4/Schedule/{id}`
- `GET /fhir/R4/Schedule?actor=Practitioner/demo-practitioner-001`
- `GET /fhir/R4/Slot/{id}`
- `GET /fhir/R4/Slot?schedule=Schedule/demo-schedule-001&status=free`
- `POST /fhir/R4/Appointment` with `Idempotency-Key`
- `GET /fhir/R4/Appointment/{id}`
- `GET /docs`

Search endpoints return FHIR `Bundle` resources with `type=searchset`. Errors use `OperationOutcome`. Schedule actor searches support a single relative reference or absolute reference whose final resource type and logical ID match a supported `Practitioner` or `Location`. Slot `schedule` uses the same single-reference behavior; comma-separated Slot status values are treated as OR alternatives. Other FHIR search modifiers and reference chaining are not implemented.

Appointment creation requires one relative `Patient/{id}`, `Practitioner/{id}`, `Location/{id}`, and `Slot/{id}` reference. Absolute references are deliberately rejected in booking requests to prevent a foreign server URL from being silently resolved to a local resource with the same logical ID. The Slot's Schedule must be active and include both the requested Practitioner and Location as actors. The Slot is locked with `SELECT FOR UPDATE`; validation, Appointment insertion, Slot transition from `free` to `busy`, and final idempotency response are committed together. Client times, when supplied, must equal Slot times; successful responses always use the Slot's times. A successful create returns `201`; an identical replay with the same key returns `200`; the same key with a different normalized request returns `409`. A different request attempting an already-booked Slot also receives `409`.

The idempotency claim and result are in the same transaction: deterministic validation outcomes are recorded and replayed, while unexpected database errors roll back the claim and booking changes so retrying the same key can safely attempt again. The database also enforces one Appointment per tenant/Slot. There is no cancellation in this milestone, so booked Slots are not released.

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

# Optional PostgreSQL checks; these refuse any database other than mock_ehr_dev.
MOCK_EHR_RUN_POSTGRES_INTEGRATION=1 uv run pytest tests/test_postgres_constraints.py -q
```

## Seed synthetic data

After migrating the service:

```bash
cd services/mock-ehr
uv run mock-ehr-seed
uv run mock-ehr-seed
```

Running the seed repeatedly does not create duplicate tenants or resources. Milestone 2B includes one tenant, one organization, two practitioners, two locations, three synthetic patients, four schedules, and 36 future slots (morning, afternoon, evening; free and unavailable statuses).

PostgreSQL integration tests include independent-session concurrent booking attempts, concurrent same-key replays, and injected database failures that verify rollback. They refuse databases other than `mock_ehr_dev`; temporary test rows and triggers are cleaned up after each test.
