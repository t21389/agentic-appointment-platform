"""Value objects for availability and appointment booking."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

ExternalPatientId = NewType("ExternalPatientId", str)
ExternalProviderId = NewType("ExternalProviderId", str)
ExternalLocationId = NewType("ExternalLocationId", str)
ExternalSlotId = NewType("ExternalSlotId", str)
ExternalAppointmentId = NewType("ExternalAppointmentId", str)


class SlotStatus(StrEnum):
    """Whether a slot is eligible for booking."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


def _validate_time_range(start: datetime, end: datetime) -> None:
    if start.utcoffset() is None or end.utcoffset() is None:
        raise ValueError("start and end must be timezone-aware")
    # Comparing in UTC also handles repeated wall times during a DST transition.
    if start.astimezone(UTC) >= end.astimezone(UTC):
        raise ValueError("start must be before end")


def _validate_duration(duration_minutes: int) -> None:
    if duration_minutes <= 0:
        raise ValueError("duration_minutes must be positive")


@dataclass(frozen=True, slots=True, kw_only=True)
class AvailabilityQuery:
    """Search window and optional preferences for a mapped provider and location."""

    provider_id: ExternalProviderId
    location_id: ExternalLocationId
    start: datetime
    end: datetime
    duration_minutes: int | None = None
    appointment_type_id: UUID | None = None

    def __post_init__(self) -> None:
        _validate_time_range(self.start, self.end)
        if self.duration_minutes is not None:
            _validate_duration(self.duration_minutes)


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotDetails:
    """Slot timing and status for a provider and location.

    An empty appointment type tuple means no platform type IDs are supplied.
    """

    slot_id: ExternalSlotId
    provider_id: ExternalProviderId
    location_id: ExternalLocationId
    start: datetime
    end: datetime
    status: SlotStatus
    appointment_type_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        _validate_time_range(self.start, self.end)
        object.__setattr__(
            self, "appointment_type_ids", tuple(self.appointment_type_ids)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AvailableSlot(SlotDetails):
    """Slot reported as available at the time of the search."""

    status: SlotStatus = field(default=SlotStatus.AVAILABLE, init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class BookingCommand:
    """References required to book a selected slot."""

    patient_id: ExternalPatientId
    provider_id: ExternalProviderId
    location_id: ExternalLocationId
    slot_id: ExternalSlotId
    appointment_type_id: UUID | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentDetails:
    """Confirmed appointment details returned by the EHR."""

    appointment_id: ExternalAppointmentId
    patient_id: ExternalPatientId
    provider_id: ExternalProviderId
    location_id: ExternalLocationId
    slot_id: ExternalSlotId
    start: datetime
    end: datetime
    duration_minutes: int
    appointment_type_id: UUID | None = None

    def __post_init__(self) -> None:
        _validate_time_range(self.start, self.end)
        _validate_duration(self.duration_minutes)


@dataclass(frozen=True, slots=True, kw_only=True)
class BookingResult:
    """Booking confirmation and whether it came from an idempotent replay."""

    appointment: AppointmentDetails
    replayed: bool = False
