"""Vendor-independent boundary for external scheduling operations."""

from typing import Protocol, runtime_checkable

from app.modules.scheduling.domain import (
    AppointmentDetails,
    AvailabilityQuery,
    AvailableSlot,
    BookingCommand,
    BookingResult,
    ExternalAppointmentId,
    ExternalSlotId,
    SlotDetails,
)


@runtime_checkable
class EHRSchedulingPort(Protocol):
    """Synchronous scheduling operations for one resolved EHR integration."""

    def search_availability(
        self, query: AvailabilityQuery
    ) -> tuple[AvailableSlot, ...]:
        """Return matching available slots, or an empty tuple if none match."""
        ...

    def get_slot(self, slot_id: ExternalSlotId) -> SlotDetails:
        """Return the current slot details or raise EHRResourceNotFound."""
        ...

    def create_appointment(
        self, command: BookingCommand, *, idempotency_key: str
    ) -> BookingResult:
        """Return a confirmed EHR booking, including on a successful replay.

        Raise EHRBookingOutcomeUnknown if the request may have committed and
        confirmation is unavailable. For recovery, reuse the original key
        with an identical command.
        """
        ...

    def get_appointment(
        self, appointment_id: ExternalAppointmentId
    ) -> AppointmentDetails:
        """Return confirmed appointment details or raise EHRResourceNotFound."""
        ...
