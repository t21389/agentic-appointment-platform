"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.root import router as root_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings

# Application Factory 
def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app_settings = settings or get_settings()
    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        description=app_settings.app_description,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.include_router(root_router)
    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()


def main() -> None:
    """Run the application with Uvicorn."""
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
