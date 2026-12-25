"""FastAPI application entry point for the independent Mock EHR service."""

from fastapi import FastAPI

from mock_ehr.api.router import router
from mock_ehr.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Mock EHR application."""
    app_settings = settings or get_settings()
    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        description=app_settings.app_description,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.include_router(router)
    return application


app = create_app()


def main() -> None:
    """Run the service with Uvicorn."""
    import uvicorn

    uvicorn.run("mock_ehr.main:app", host="0.0.0.0", port=8081, reload=False)
