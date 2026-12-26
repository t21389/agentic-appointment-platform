"""FastAPI application entry point for the independent Mock EHR service."""

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from mock_ehr.api.router import router
from mock_ehr.core.config import Settings, get_settings
from mock_ehr.schemas.errors import operation_outcome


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

    @application.exception_handler(HTTPException)
    async def fhir_http_exception_handler(_, exc: HTTPException):
        if (
            isinstance(exc.detail, dict)
            and exc.detail.get("resourceType") == "OperationOutcome"
        ):
            return JSONResponse(status_code=exc.status_code, content=exc.detail)
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @application.exception_handler(RequestValidationError)
    async def fhir_validation_exception_handler(_, __: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content=operation_outcome(
                "invalid",
                "The FHIR request is malformed or does not meet the supported profile.",
            ),
            media_type="application/fhir+json",
        )

    return application


app = create_app()


def main() -> None:
    """Run the service with Uvicorn."""
    import uvicorn

    uvicorn.run("mock_ehr.main:app", host="0.0.0.0", port=8081, reload=False)
