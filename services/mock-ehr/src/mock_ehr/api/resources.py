"""Read-only FHIR R4 Patient, Practitioner, Organization, and Location APIs."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi import status as http_status
from sqlalchemy import select
from sqlalchemy.orm import Session

from mock_ehr.core.database import get_db_session
from mock_ehr.domain.tenant import DEMO_TENANT_ID
from mock_ehr.models.resources import Location, Organization, Patient, Practitioner
from mock_ehr.schemas.bundle import searchset
from mock_ehr.schemas.errors import operation_outcome
from mock_ehr.schemas.fhir import (
    location_resource,
    organization_resource,
    patient_resource,
    practitioner_resource,
)

router = APIRouter(prefix="/fhir/R4", tags=["FHIR R4 resources"])


def _missing(resource_type: str) -> HTTPException:
    return HTTPException(
        status_code=http_status.HTTP_404_NOT_FOUND,
        detail=operation_outcome("not-found", f"{resource_type} not found"),
    )


@router.get("/Patient/{id}")
def get_patient(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    patient = session.scalar(
        select(Patient).where(
            Patient.tenant_id == DEMO_TENANT_ID,
            Patient.fhir_id == id,
        )
    )
    if patient is None:
        raise _missing("Patient")
    return patient_resource(patient)


@router.get("/Patient")
def search_patients(
    request: Request,
    identifier: str | None = None,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    statement = select(Patient).where(Patient.tenant_id == DEMO_TENANT_ID)
    if identifier:
        value = identifier.split("|", 1)[-1]
        statement = statement.where(Patient.identifier_value == value)
    patients = list(session.scalars(statement).all())
    resources = [patient_resource(patient) for patient in patients]
    return searchset(resources, str(request.url))


@router.get("/Practitioner/{id}")
def get_practitioner(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    practitioner = session.scalar(
        select(Practitioner).where(
            Practitioner.tenant_id == DEMO_TENANT_ID,
            Practitioner.fhir_id == id,
        )
    )
    if practitioner is None:
        raise _missing("Practitioner")
    return practitioner_resource(practitioner)


@router.get("/Practitioner")
def search_practitioners(
    request: Request,
    identifier: str | None = None,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    statement = select(Practitioner).where(Practitioner.tenant_id == DEMO_TENANT_ID)
    if identifier:
        value = identifier.split("|", 1)[-1]
        statement = statement.where(Practitioner.identifier_value == value)
    practitioners = list(session.scalars(statement).all())
    resources = [practitioner_resource(row) for row in practitioners]
    return searchset(resources, str(request.url))


@router.get("/Organization/{id}")
def get_organization(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    organization = session.scalar(
        select(Organization).where(
            Organization.tenant_id == DEMO_TENANT_ID,
            Organization.fhir_id == id,
        )
    )
    if organization is None:
        raise _missing("Organization")
    return organization_resource(organization)


@router.get("/Location/{id}")
def get_location(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    location = session.scalar(
        select(Location).where(
            Location.tenant_id == DEMO_TENANT_ID,
            Location.fhir_id == id,
        )
    )
    if location is None:
        raise _missing("Location")
    return location_resource(location)


@router.get("/Location")
def search_locations(
    request: Request,
    status: str | None = None,
    name: str | None = None,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    statement = select(Location).where(Location.tenant_id == DEMO_TENANT_ID)
    if status:
        if status not in {"active", "suspended", "inactive"}:
            raise HTTPException(
                status_code=http_status.HTTP_400_BAD_REQUEST,
                detail=operation_outcome(
                    "invalid",
                    "status must be active, suspended, or inactive",
                ),
            )
        statement = statement.where(Location.status == status)
    if name:
        statement = statement.where(Location.name.ilike(f"%{name}%"))
    locations = list(session.scalars(statement).all())
    resources = [location_resource(row) for row in locations]
    return searchset(resources, str(request.url))
