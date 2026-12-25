# Local PostgreSQL

The root [Compose configuration](../../docker-compose.yml) has an opt-in PostgreSQL service with a named volume. The backend runs on the host and connects through `localhost`.

## Configure and start

An existing Docker container named `legacy-postgres` maps host port `5432` and has persistent storage. Reuse it if it is your intended database; do not start the project Compose database at the same time. At the latest check, `legacy-postgres` was running and accepting connections; the Compose container was stopped.

From the repository root, start the existing container only if it is stopped, then verify it:

```bash
docker start legacy-postgres
docker exec --user postgres legacy-postgres pg_isready -U postgres -d master
```

For the existing container, create/update `backend/.env` with `DATABASE_URL=` (empty), `DATABASE_HOST=localhost`, `DATABASE_PORT=5432`, `DATABASE_NAME=master`, `DATABASE_USERNAME=postgres`, and `DATABASE_PASSWORD` set to that container's configured password. The local `.env` is Git-ignored; do not commit or share it.

If you instead choose the project-managed Compose database, first stop `legacy-postgres` to free port `5432`. Copy the safe example, then use those example credentials for the Compose database:

```bash
cp backend/.env.example backend/.env
docker compose --env-file backend/.env --profile local-db up -d --wait postgres
```

The Compose service exposes configurable `DATABASE_PORT` (default `5432`) and stores data in named volume `postgres_data`. Do not run both containers on the same host port.

## Inspect and stop

For the existing container:

```bash
docker ps --filter name=legacy-postgres
docker logs -f legacy-postgres
docker exec legacy-postgres pg_isready -U postgres -d master
docker stop legacy-postgres
```

For the project-managed Compose service:

```bash
# Show service state and health
docker compose --env-file backend/.env --profile local-db ps postgres

# Follow PostgreSQL logs
docker compose --env-file backend/.env --profile local-db logs -f postgres

# Check PostgreSQL readiness inside the container
docker compose --env-file backend/.env --profile local-db exec postgres \
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

# Stop the service; the named data volume is retained
docker compose --env-file backend/.env --profile local-db stop postgres

# Remove the container/network; the named data volume is retained
docker compose --env-file backend/.env --profile local-db down
```

To intentionally delete the Compose database volume as well, run `docker compose --env-file backend/.env --profile local-db down -v`. This is destructive. The existing `legacy-postgres` data volume is separate.

## Connect with a VS Code PostgreSQL extension

Create a new PostgreSQL connection using the settings for the running container. For the current `legacy-postgres` container, use:

- **Host:** `localhost` (or `127.0.0.1`)
- **Port:** `5432`
- **Database:** `master`
- **Username:** `postgres`
- **Password:** use the same local container password stored in `backend/.env`; do not paste it into source-controlled workspace settings.
- **SSL:** use the extension's default/prefer setting for local Docker, or disable SSL if the extension requires an explicit local choice.

If using the project Compose database instead, use the database name, username, and password in `backend/.env` and make sure `legacy-postgres` is stopped so only one container binds port `5432`.

## Connect and migrate

With PostgreSQL running, from `backend/`:

```bash
uv sync --dev
uv run alembic upgrade head
```

The app and Alembic read the PostgreSQL connection fields from `.env` through Pydantic Settings. Use `DATABASE_URL` to provide a complete SQLAlchemy URL explicitly; otherwise the URL is assembled from `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, `DATABASE_USERNAME`, and `DATABASE_PASSWORD`. No application tables or migrations are included yet.

For the dedicated development database, set `DATABASE_NAME=appointment_platform_dev` and point `DATABASE_URL` at that database. The migration and application will not modify `master`.

Tests use `TEST_DATABASE_URL`, defaulting to an isolated in-memory SQLite database; they do not require or connect to PostgreSQL.
