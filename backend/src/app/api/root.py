"""Root API endpoint."""

from fastapi import APIRouter

router = APIRouter(tags=["root"])


@router.get("/", summary="API root")
def read_root() -> dict[str, str]:
    """Return basic API identity information."""
    return {
        "name": "Agentic Appointment Platform API",
        "version": "v1",
        "status": "ok",
    }
