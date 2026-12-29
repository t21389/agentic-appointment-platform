"""Tests for immutable scheduling values and their runtime invariants."""

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.modules.scheduling.domain import (
    AppointmentDetails,
    AvailabilityQuery,
    AvailableSlot,
    BookingCommand,
    BookingResult,
    ExternalAppointmentId,
    ExternalLocationId,
    ExternalPatientId,
    ExternalProviderId,
    ExternalSlotId,
    SlotDetails,
    SlotStatus,
)

START = datetime(2026, 12, 29, 9, tzinfo=UTC)
END = datetime(2026, 12, 29, 9, 30, tzinfo=UTC)
PROVIDER = ExternalProviderId("provider:001")
LOCATION = ExternalLocationId("location:001")
PATIENT = ExternalPatientId("patient:001")
SLOT = ExternalSlotId("slot:001")
APPOINTMENT = ExternalAppointmentId("appointment:001")


def test_construct_availability_query() -> None:
    query = AvailabilityQuery(
        provider_id=PROVIDER, location_id=LOCATION, start=START, end=END
    )
    assert (query.provider_id, query.location_id) == (PROVIDER, LOCATION)
    assert (query.start, query.end) == (START, END)
    assert query.duration_minutes is None
    assert query.appointment_type_id is None

    type_id = uuid4()
    filtered = replace(query, duration_minutes=30, appointment_type_id=type_id)
    assert filtered.duration_minutes == 30
    assert filtered.appointment_type_id == type_id


def test_construct_slot_values() -> None:
    details = SlotDetails(
        slot_id=SLOT,
        provider_id=PROVIDER,
        location_id=LOCATION,
        start=START,
        end=END,
        status=SlotStatus.UNAVAILABLE,
    )
    available = AvailableSlot(
        slot_id=SLOT, provider_id=PROVIDER, location_id=LOCATION, start=START, end=END
    )
    assert details.status is SlotStatus.UNAVAILABLE
    assert available.status is SlotStatus.AVAILABLE
    assert details.slot_id == available.slot_id == SLOT
    assert details.appointment_type_ids == available.appointment_type_ids == ()


def test_construct_booking_command_and_confirmation() -> None:
    type_id = uuid4()
    command = BookingCommand(
        patient_id=PATIENT,
        provider_id=PROVIDER,
        location_id=LOCATION,
        slot_id=SLOT,
        appointment_type_id=type_id,
    )
    appointment = AppointmentDetails(
        appointment_id=APPOINTMENT,
        patient_id=command.patient_id,
        provider_id=command.provider_id,
        location_id=command.location_id,
        slot_id=command.slot_id,
        start=START,
        end=END,
        duration_minutes=30,
        appointment_type_id=command.appointment_type_id,
    )
    result = BookingResult(appointment=appointment)
    replay = replace(result, replayed=True)

    assert replay.appointment is result.appointment is appointment
    assert appointment.appointment_id == APPOINTMENT
    assert appointment.appointment_type_id == type_id
    assert result.replayed is False
    assert replay.replayed is True


@pytest.fixture
def timed_value(
    request: pytest.FixtureRequest,
) -> AvailabilityQuery | SlotDetails | AppointmentDetails:
    common = dict(provider_id=PROVIDER, location_id=LOCATION, start=START, end=END)
    match request.param:
        case "query":
            return AvailabilityQuery(**common)
        case "slot":
            return SlotDetails(**common, slot_id=SLOT, status=SlotStatus.UNAVAILABLE)
        case "available":
            return AvailableSlot(**common, slot_id=SLOT)
        case "appointment":
            return AppointmentDetails(
                **common,
                appointment_id=APPOINTMENT,
                patient_id=PATIENT,
                slot_id=SLOT,
                duration_minutes=30,
            )
        case _:
            raise ValueError(f"Unexpected timed value: {request.param}")


@pytest.mark.parametrize(
    "timed_value", ["query", "slot", "available", "appointment"], indirect=True
)
@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (START.replace(tzinfo=None), END, "timezone-aware"),
        (START, END.replace(tzinfo=None), "timezone-aware"),
        (START, START, "start must be before end"),
        (END, START, "start must be before end"),
    ],
)
def test_timed_values_reject_invalid_ranges(
    timed_value: AvailabilityQuery | SlotDetails | AppointmentDetails,
    start: datetime,
    end: datetime,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        replace(timed_value, start=start, end=end)


@pytest.mark.parametrize("timed_value", ["query", "appointment"], indirect=True)
@pytest.mark.parametrize("duration", [0, -1])
def test_values_reject_non_positive_durations(
    timed_value: AvailabilityQuery | AppointmentDetails, duration: int
) -> None:
    with pytest.raises(ValueError, match="duration_minutes must be positive"):
        replace(timed_value, duration_minutes=duration)


def test_time_range_compares_instants_during_dst_fallback() -> None:
    zone = ZoneInfo("America/New_York")
    start = datetime(2026, 11, 1, 1, 45, tzinfo=zone)
    end = datetime(2026, 11, 1, 1, 15, tzinfo=zone, fold=1)
    query = AvailabilityQuery(
        provider_id=PROVIDER, location_id=LOCATION, start=start, end=end
    )

    with pytest.raises(ValueError, match="start must be before end"):
        replace(query, start=end, end=start)


def test_available_slot_is_frozen() -> None:
    slot = AvailableSlot(
        slot_id=SLOT, provider_id=PROVIDER, location_id=LOCATION, start=START, end=END
    )

    with pytest.raises(FrozenInstanceError):
        setattr(slot, "status", SlotStatus.UNAVAILABLE)


def test_slot_copies_appointment_type_ids_into_an_immutable_tuple() -> None:
    first, second = uuid4(), uuid4()
    mutable_ids = [first, second]
    slot = AvailableSlot(
        slot_id=SLOT,
        provider_id=PROVIDER,
        location_id=LOCATION,
        start=START,
        end=END,
        appointment_type_ids=mutable_ids,  # type: ignore[arg-type]
    )
    mutable_ids.clear()

    assert slot.appointment_type_ids == (first, second)
    assert isinstance(slot.appointment_type_ids, tuple)
