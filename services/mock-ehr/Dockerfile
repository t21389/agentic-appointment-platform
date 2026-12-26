FROM python:3.14-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./

RUN pip install --no-cache-dir uv && uv sync --no-dev

EXPOSE 8081

CMD ["uv", "run", "uvicorn", "mock_ehr.main:app", "--host", "0.0.0.0", "--port", "8081"]
