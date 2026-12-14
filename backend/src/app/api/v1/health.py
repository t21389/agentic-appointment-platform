"""Health and readiness endpoints."""

from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness check")
def live() -> dict[str, str]:
    """Confirm that the application process is running."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness check")
def ready() -> dict[str, str]:
    """Confirm application readiness before database checks are added."""
    return {"status": "ready"}

