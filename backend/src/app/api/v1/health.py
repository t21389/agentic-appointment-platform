"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db_session

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness check")
def live() -> dict[str, str]:
    """Confirm that the application process is running."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness check")
def ready(session: Session = Depends(get_db_session)) -> dict[str, str]:
    """Check application and database readiness without leaking details."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service not ready",
        ) from error

    return {"status": "ready", "database": "ok"}
