"""Transactional FHIR R4 Appointment creation and read endpoints."""

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi import status as http_status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from mock_ehr.core.database import get_db_session
from mock_ehr.domain.booking import (
    BookingResult,
    appointment_resource,
    create_appointment,
)
from mock_ehr.domain.tenant import DEMO_TENANT_ID
from mock_ehr.models.resources import Appointment
from mock_ehr.schemas.appointment import AppointmentCreateFHIR
from mock_ehr.schemas.errors import operation_outcome

router = APIRouter(prefix="/fhir/R4", tags=["FHIR R4 Appointment"])


def _response(result: BookingResult) -> Response:
    headers: dict[str, str] = {}
    if result.status_code == http_status.HTTP_201_CREATED:
        headers["Location"] = f"/fhir/R4/Appointment/{result.body['id']}"
    if result.replayed:
        headers["Idempotency-Replayed"] = "true"
    return Response(
        content=json.dumps(result.body),
        status_code=result.status_code,
        media_type="application/fhir+json",
        headers=headers,
    )


@router.post("/Appointment", response_model=None)
def post_appointment(
    request: AppointmentCreateFHIR,
    idempotency_key: str = Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=200,
    ),
    session: Session = Depends(get_db_session),
) -> Response:
    """Create one Appointment and mark its Slot busy in a single transaction."""
    key = idempotency_key.strip()
    if not key:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=operation_outcome("invalid", "Idempotency-Key must not be blank."),
        )
    try:
        result = create_appointment(
            session,
            tenant_id=DEMO_TENANT_ID,
            idempotency_key=key,
            request=request,
        )
    except IntegrityError:
        result = BookingResult(
            status_code=http_status.HTTP_409_CONFLICT,
            body=operation_outcome(
                "conflict",
                "The Slot was booked by another request or a booking constraint "
                "conflicted.",
            ),
        )
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=operation_outcome(
                "transient",
                "The booking outcome could not be confirmed. Retry with the same "
                "Idempotency-Key.",
            ),
        ) from error
    return _response(result)


@router.get("/Appointment/{id}")
def get_appointment(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    """Read an Appointment scoped to the fixed local development tenant."""
    appointment = session.scalar(
        select(Appointment).where(
            Appointment.tenant_id == DEMO_TENANT_ID,
            Appointment.fhir_id == id,
        )
    )
    if appointment is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=operation_outcome("not-found", "Appointment not found."),
        )
    return appointment_resource(appointment)
