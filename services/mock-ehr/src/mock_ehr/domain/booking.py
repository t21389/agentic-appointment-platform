"""Atomic tenant-scoped Appointment booking and idempotency service."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from mock_ehr.models.resources import (
    Appointment,
    IdempotencyRecord,
    Location,
    Patient,
    Practitioner,
    Schedule,
    ScheduleActor,
    Slot,
)
from mock_ehr.schemas.appointment import (
    AppointmentCreateFHIR,
    AppointmentFHIR,
    AppointmentParticipantFHIR,
)
from mock_ehr.schemas.errors import operation_outcome

CREATE_APPOINTMENT_OPERATION = "POST /fhir/R4/Appointment"
_REFERENCE_ID_PATTERN = re.compile(r"^[A-Za-z0-9.-]{1,64}$")


@dataclass(frozen=True)
class BookingResult:
    """Final FHIR response and HTTP metadata from one booking attempt."""

    status_code: int
    body: dict[str, object]
    replayed: bool = False


def _outcome(code: str, message: str, http_code: int) -> BookingResult:
    return BookingResult(
        status_code=http_code,
        body=operation_outcome(code, message),
    )


def _parse_reference(reference: str, expected_type: str) -> str | None:
    """Return an ID from the supported relative FHIR reference form only."""
    parts = reference.rstrip("/").split("/")
    if (
        len(parts) != 2
        or parts[0] != expected_type
        or not _REFERENCE_ID_PATTERN.fullmatch(parts[1])
    ):
        return None
    return parts[1]


def _canonical_fingerprint(request: AppointmentCreateFHIR) -> str:
    canonical_body = json.dumps(
        request.model_dump(mode="json", by_alias=True, exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical_body.encode("utf-8")).hexdigest()


def _utc(value: datetime) -> datetime:
    """Normalize stored or request instants for comparison (SQLite drops tzinfo)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _fhir_datetime(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime for FHIR JSON serialization."""
    return _utc(value)


def _claim_idempotency(
    session: Session,
    *,
    tenant_id: UUID,
    key: str,
    fingerprint: str,
) -> tuple[IdempotencyRecord | None, BookingResult | None]:
    values = {
        "id": uuid4(),
        "tenant_id": tenant_id,
        "operation": CREATE_APPOINTMENT_OPERATION,
        "key": key,
        "request_fingerprint": fingerprint,
        "response_status": None,
        "response_body": None,
    }
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        statement = postgresql_insert(IdempotencyRecord).values(**values)
    elif dialect_name == "sqlite":
        statement = sqlite_insert(IdempotencyRecord).values(**values)
    else:
        raise RuntimeError(f"Unsupported idempotency database dialect: {dialect_name}")

    inserted_id = session.scalar(
        statement.on_conflict_do_nothing(
            index_elements=[
                IdempotencyRecord.tenant_id,
                IdempotencyRecord.operation,
                IdempotencyRecord.key,
            ]
        ).returning(IdempotencyRecord.id)
    )
    if inserted_id is not None:
        return session.get(IdempotencyRecord, inserted_id), None

    existing = session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.tenant_id == tenant_id,
            IdempotencyRecord.operation == CREATE_APPOINTMENT_OPERATION,
            IdempotencyRecord.key == key,
        )
    )
    if (
        existing is None
        or existing.response_status is None
        or existing.response_body is None
    ):
        return None, _outcome(
            "transient",
            "The request outcome is still being finalized; retry with the same key.",
            503,
        )
    if existing.request_fingerprint != fingerprint:
        return None, _outcome(
            "conflict",
            "This Idempotency-Key was already used with a different request.",
            409,
        )

    replay_status = 200 if existing.response_status == 201 else existing.response_status
    return None, BookingResult(
        status_code=replay_status,
        body=existing.response_body,
        replayed=True,
    )


def _complete_idempotency(
    session: Session,
    record: IdempotencyRecord,
    result: BookingResult,
) -> None:
    record.response_status = result.status_code
    record.response_body = result.body
    session.flush()


def _resolve_actor_reference(
    reference: str,
    resource_type: str,
    model: type[Patient] | type[Practitioner] | type[Location],
    tenant_id: UUID,
    session: Session,
):
    logical_id = _parse_reference(reference, resource_type)
    if logical_id is None:
        return None, _outcome(
            "invalid",
            f"Appointment participant must reference a valid {resource_type}.",
            400,
        )
    actor = session.scalar(
        select(model).where(
            model.tenant_id == tenant_id,
            model.fhir_id == logical_id,
        )
    )
    if actor is None:
        return None, _outcome(
            "not-found",
            "One or more referenced resources are unavailable.",
            404,
        )
    return actor, None


def _schedule_has_actor(
    session: Session,
    *,
    tenant_id: UUID,
    schedule_id: UUID,
    practitioner_id: UUID,
    location_id: UUID,
) -> bool:
    practitioner_exists = session.scalar(
        select(ScheduleActor.id).where(
            ScheduleActor.tenant_id == tenant_id,
            ScheduleActor.schedule_id == schedule_id,
            ScheduleActor.practitioner_id == practitioner_id,
        )
    )
    location_exists = session.scalar(
        select(ScheduleActor.id).where(
            ScheduleActor.tenant_id == tenant_id,
            ScheduleActor.schedule_id == schedule_id,
            ScheduleActor.location_id == location_id,
        )
    )
    return practitioner_exists is not None and location_exists is not None


def _appointment_type_matches(
    requested: dict[str, object] | None,
    supported: list[dict] | None,
) -> bool:
    if requested is None or not supported:
        return True

    def codes(concept: dict) -> set[tuple[str | None, str | None]]:
        return {
            (coding.get("system"), coding.get("code"))
            for coding in concept.get("coding", [])
            if isinstance(coding, dict) and coding.get("code") is not None
        }

    requested_codes = codes(requested)
    for supported_concept in supported:
        if requested_codes and requested_codes.intersection(codes(supported_concept)):
            return True
        if (
            not requested_codes
            and requested.get("text")
            and requested.get("text") == supported_concept.get("text")
        ):
            return True
    return False


def appointment_resource(appointment: Appointment) -> dict[str, object]:
    """Serialize a persisted Appointment using its associated FHIR references."""
    resource = AppointmentFHIR(
        id=appointment.fhir_id,
        status="booked",
        serviceType=appointment.service_type,
        appointmentType=appointment.appointment_type,
        reasonCode=appointment.reason_code,
        start=_fhir_datetime(appointment.start_at),
        end=_fhir_datetime(appointment.end_at),
        minutesDuration=appointment.minutes_duration,
        created=_fhir_datetime(appointment.created_at),
        slot=[{"reference": f"Slot/{appointment.slot.fhir_id}"}],
        participant=[
            AppointmentParticipantFHIR(
                actor={"reference": f"Patient/{appointment.patient.fhir_id}"},
                required="required",
                status="accepted",
            ),
            AppointmentParticipantFHIR(
                actor={"reference": f"Practitioner/{appointment.practitioner.fhir_id}"},
                required="required",
                status="accepted",
            ),
            AppointmentParticipantFHIR(
                actor={"reference": f"Location/{appointment.location.fhir_id}"},
                required="required",
                status="accepted",
            ),
        ],
        comment=appointment.comment,
    )
    return resource.model_dump(mode="json", by_alias=True, exclude_none=True)


def create_appointment(
    session: Session,
    *,
    tenant_id: UUID,
    idempotency_key: str,
    request: AppointmentCreateFHIR,
) -> BookingResult:
    """Claim idempotency and book a Slot atomically in one database transaction."""
    fingerprint = _canonical_fingerprint(request)

    with session.begin():
        idempotency_record, prior_result = _claim_idempotency(
            session,
            tenant_id=tenant_id,
            key=idempotency_key,
            fingerprint=fingerprint,
        )
        if prior_result is not None:
            return prior_result
        assert idempotency_record is not None

        slot_logical_id = _parse_reference(request.slot[0].reference, "Slot")
        if slot_logical_id is None:
            result = _outcome("invalid", "slot must reference a valid Slot.", 400)
            _complete_idempotency(session, idempotency_record, result)
            return result

        slot = session.scalar(
            select(Slot)
            .where(
                Slot.tenant_id == tenant_id,
                Slot.fhir_id == slot_logical_id,
            )
            .with_for_update()
        )
        if slot is None:
            result = _outcome(
                "not-found",
                "One or more referenced resources are unavailable.",
                404,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result
        if slot.status != "free":
            result = _outcome(
                "conflict",
                "The selected Slot is no longer available.",
                409,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result

        schedule = session.scalar(
            select(Schedule).where(
                Schedule.tenant_id == tenant_id,
                Schedule.id == slot.schedule_id,
            )
        )
        if schedule is None:
            result = _outcome(
                "not-found",
                "One or more referenced resources are unavailable.",
                404,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result
        if not schedule.active:
            result = _outcome("conflict", "The Schedule is not active.", 409)
            _complete_idempotency(session, idempotency_record, result)
            return result
        if _utc(slot.start_at) < _utc(schedule.planning_start) or _utc(
            slot.end_at
        ) > _utc(schedule.planning_end):
            result = _outcome(
                "invalid",
                "The Slot is outside its Schedule planning horizon.",
                422,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result

        participant_by_type = {
            participant.actor.reference.split("/")[-2]: participant
            for participant in request.participant
        }
        resolved: dict[str, object] = {}
        for resource_type, model in (
            ("Patient", Patient),
            ("Practitioner", Practitioner),
            ("Location", Location),
        ):
            participant = participant_by_type[resource_type]
            actor, error = _resolve_actor_reference(
                participant.actor.reference,
                resource_type,
                model,
                tenant_id,
                session,
            )
            if error is not None:
                _complete_idempotency(session, idempotency_record, error)
                return error
            resolved[resource_type] = actor

        patient = resolved["Patient"]
        practitioner = resolved["Practitioner"]
        location = resolved["Location"]
        assert isinstance(patient, Patient)
        assert isinstance(practitioner, Practitioner)
        assert isinstance(location, Location)

        if not _schedule_has_actor(
            session,
            tenant_id=tenant_id,
            schedule_id=schedule.id,
            practitioner_id=practitioner.id,
            location_id=location.id,
        ):
            result = _outcome(
                "invalid",
                "The Practitioner and Location must both be actors on the Slot "
                "Schedule.",
                422,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result

        if request.start is not None and request.end is not None:
            if _utc(request.start) != _utc(slot.start_at) or _utc(request.end) != _utc(
                slot.end_at
            ):
                result = _outcome(
                    "conflict",
                    "Appointment start and end must match the selected Slot.",
                    409,
                )
                _complete_idempotency(session, idempotency_record, result)
                return result

        duration_seconds = int(
            (_utc(slot.end_at) - _utc(slot.start_at)).total_seconds()
        )
        if duration_seconds <= 0 or duration_seconds % 60:
            result = _outcome(
                "invalid",
                "The selected Slot duration cannot be represented in minutes.",
                422,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result
        duration_minutes = duration_seconds // 60
        if (
            request.minutesDuration is not None
            and request.minutesDuration != duration_minutes
        ):
            result = _outcome(
                "conflict",
                "minutesDuration must match the selected Slot duration.",
                409,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result

        requested_type = (
            request.appointmentType.model_dump(mode="json", exclude_none=True)
            if request.appointmentType is not None
            else None
        )
        if not _appointment_type_matches(requested_type, slot.appointment_type):
            result = _outcome(
                "invalid",
                "The requested appointmentType is not supported by the selected Slot.",
                422,
            )
            _complete_idempotency(session, idempotency_record, result)
            return result
        if requested_type is None and slot.appointment_type:
            requested_type = slot.appointment_type[0]

        appointment = Appointment(
            id=uuid4(),
            fhir_id=str(uuid4()),
            tenant_id=tenant_id,
            patient_id=patient.id,
            practitioner_id=practitioner.id,
            location_id=location.id,
            slot_id=slot.id,
            status="booked",
            service_type=(
                [
                    item.model_dump(mode="json", exclude_none=True)
                    for item in request.serviceType
                ]
                if request.serviceType is not None
                else None
            ),
            appointment_type=requested_type,
            reason_code=(
                [
                    item.model_dump(mode="json", exclude_none=True)
                    for item in request.reasonCode
                ]
                if request.reasonCode is not None
                else None
            ),
            start_at=slot.start_at,
            end_at=slot.end_at,
            minutes_duration=duration_minutes,
            comment=request.comment,
        )
        session.add(appointment)
        slot.status = "busy"
        session.flush()

        result = BookingResult(status_code=201, body=appointment_resource(appointment))
        _complete_idempotency(session, idempotency_record, result)
        return result
