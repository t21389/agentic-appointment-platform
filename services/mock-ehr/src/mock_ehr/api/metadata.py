"""FHIR R4 CapabilityStatement endpoint."""

from fastapi import APIRouter

router = APIRouter(tags=["FHIR R4"])


@router.get("/fhir/R4/metadata", summary="FHIR R4 capability statement")
def metadata() -> dict[str, object]:
    """Return capabilities for implemented FHIR read/search endpoints."""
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
                        "Authentication is not implemented in this local simulator."
                    )
                },
                "resource": [
                    {
                        "type": "Patient",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [{"name": "identifier", "type": "token"}],
                    },
                    {
                        "type": "Practitioner",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [{"name": "identifier", "type": "token"}],
                    },
                    {
                        "type": "Organization",
                        "interaction": [{"code": "read"}],
                    },
                    {
                        "type": "Location",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [
                            {"name": "status", "type": "token"},
                            {"name": "name", "type": "string"},
                        ],
                    },
                    {
                        "type": "Schedule",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [
                            {
                                "name": "actor",
                                "type": "reference",
                                "target": ["Practitioner", "Location"],
                            }
                        ],
                    },
                    {
                        "type": "Slot",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "searchParam": [
                            {
                                "name": "schedule",
                                "type": "reference",
                                "target": ["Schedule"],
                            },
                            {"name": "status", "type": "token"},
                        ],
                    },
                    {
                        "type": "Appointment",
                        "interaction": [
                            {"code": "read"},
                            {"code": "create"},
                        ],
                    },
                ],
            }
        ],
    }
