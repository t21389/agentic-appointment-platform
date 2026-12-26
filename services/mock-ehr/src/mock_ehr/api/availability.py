"""Read-only FHIR R4 Schedule and Slot endpoints."""

from collections.abc import Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi import status as http_status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from mock_ehr.core.database import get_db_session
from mock_ehr.domain.tenant import DEMO_TENANT_ID
from mock_ehr.models.resources import (
    Location,
    Practitioner,
    Schedule,
    ScheduleActor,
    Slot,
)
from mock_ehr.schemas.bundle import searchset
from mock_ehr.schemas.errors import operation_outcome
from mock_ehr.schemas.fhir import (
    ScheduleFHIR,
    SlotFHIR,
    schedule_resource,
    slot_resource,
)

router = APIRouter(prefix="/fhir/R4", tags=["FHIR R4 availability"])
SLOT_STATUSES = {
    "busy",
    "free",
    "busy-unavailable",
    "busy-tentative",
    "entered-in-error",
}


def _not_found(resource_type: str) -> HTTPException:
    return HTTPException(
        status_code=http_status.HTTP_404_NOT_FOUND,
        detail=operation_outcome("not-found", f"{resource_type} not found"),
    )


def _invalid_reference(value: str, expected_types: set[str]) -> tuple[str, str]:
    """Parse relative or absolute FHIR references for the supported target types."""
    parts = [part for part in value.rstrip("/").split("/") if part]
    if len(parts) < 2 or parts[-2] not in expected_types or parts[-1] == "_history":
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=operation_outcome(
                "invalid",
                "Malformed or unsupported FHIR reference",
            ),
        )
    resource_id = parts[-1]
    if resource_id in {"", "_history"}:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=operation_outcome(
                "invalid",
                "Malformed or unsupported FHIR reference",
            ),
        )
    return parts[-2], resource_id


def _actor_exists(resource_type: str, resource_id: str):
    actor_query = select(ScheduleActor.id).where(
        ScheduleActor.tenant_id == DEMO_TENANT_ID,
        ScheduleActor.schedule_id == Schedule.id,
    )
    if resource_type == "Practitioner":
        actor_query = actor_query.join(
            Practitioner,
            (Practitioner.tenant_id == ScheduleActor.tenant_id)
            & (Practitioner.id == ScheduleActor.practitioner_id),
        ).where(
            Practitioner.tenant_id == DEMO_TENANT_ID,
            Practitioner.fhir_id == resource_id,
        )
    else:
        actor_query = actor_query.join(
            Location,
            (Location.tenant_id == ScheduleActor.tenant_id)
            & (Location.id == ScheduleActor.location_id),
        ).where(
            Location.tenant_id == DEMO_TENANT_ID,
            Location.fhir_id == resource_id,
        )
    return actor_query.exists()


def _schedule_query():
    return (
        select(Schedule)
        .where(Schedule.tenant_id == DEMO_TENANT_ID)
        .options(
            selectinload(Schedule.actors).joinedload(ScheduleActor.practitioner),
            selectinload(Schedule.actors).joinedload(ScheduleActor.location),
        )
    )


@router.get(
    "/Schedule/{id}",
    response_model=ScheduleFHIR,
    response_model_exclude_none=True,
)
def get_schedule(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    schedule = session.scalar(_schedule_query().where(Schedule.fhir_id == id))
    if schedule is None:
        raise _not_found("Schedule")
    return schedule_resource(schedule)


@router.get("/Schedule", response_model=dict[str, object])
def search_schedules(
    request: Request,
    actor: str | None = None,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    statement = _schedule_query()
    if actor:
        actor_type, actor_id = _invalid_reference(actor, {"Practitioner", "Location"})
        statement = statement.where(_actor_exists(actor_type, actor_id))
    schedules = list(session.scalars(statement).unique().all())
    return searchset(
        [schedule_resource(schedule) for schedule in schedules],
        str(request.url),
    )


@router.get("/Slot/{id}", response_model=SlotFHIR, response_model_exclude_none=True)
def get_slot(
    id: str,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    slot = session.scalar(
        select(Slot)
        .where(Slot.tenant_id == DEMO_TENANT_ID, Slot.fhir_id == id)
        .options(joinedload(Slot.schedule))
    )
    if slot is None:
        raise _not_found("Slot")
    return slot_resource(slot)


@router.get("/Slot", response_model=dict[str, object])
def search_slots(
    request: Request,
    schedule: str | None = None,
    status: str | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    statement = (
        select(Slot)
        .where(Slot.tenant_id == DEMO_TENANT_ID)
        .options(joinedload(Slot.schedule))
        .order_by(Slot.start_at, Slot.fhir_id)
    )
    if schedule:
        resource_type, schedule_id = _invalid_reference(schedule, {"Schedule"})
        assert resource_type == "Schedule"
        statement = statement.join(
            Schedule,
            (Schedule.id == Slot.schedule_id) & (Schedule.tenant_id == Slot.tenant_id),
        ).where(
            Schedule.tenant_id == DEMO_TENANT_ID,
            Schedule.fhir_id == schedule_id,
        )
    if status:
        requested_statuses: Sequence[str] = tuple(status.split(","))
        if any(value not in SLOT_STATUSES for value in requested_statuses):
            raise HTTPException(
                status_code=http_status.HTTP_400_BAD_REQUEST,
                detail=operation_outcome("invalid", "Unsupported Slot status"),
            )
        statement = statement.where(Slot.status.in_(requested_statuses))

    slots = list(session.scalars(statement).unique().all())
    return searchset([slot_resource(slot) for slot in slots], str(request.url))
