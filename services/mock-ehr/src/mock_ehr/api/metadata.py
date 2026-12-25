"""FHIR R4 CapabilityStatement endpoint."""

from fastapi import APIRouter

router = APIRouter(tags=["FHIR R4"])


@router.get("/fhir/R4/metadata", summary="FHIR R4 capability statement")
def metadata() -> dict[str, object]:
    """Return capabilities for implemented Milestone 1 endpoints only."""
    return {
        "resourceType": "CapabilityStatement",
        "status": "active",
        "date": "2026-12-25",
        "kind": "instance",
        "fhirVersion": "4.0.1",
        "format": ["json"],
        "rest": [
            {
                "mode": "server",
                "security": {
                    "description": (
                        "Authentication is not implemented in Mock EHR Milestone 1."
                    )
                },
                "resource": [],
            }
        ],
    }
