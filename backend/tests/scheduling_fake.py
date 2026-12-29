"""An in-memory EHR double shared by the scheduling contract tests."""

from datetime import UTC, datetime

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
from app.modules.scheduling.errors import (
    EHRBookingConflict,
    EHRBookingOutcomeUnknown,
    EHRIdempotencyConflict,
    EHRResourceNotFound,
    EHRSchedulingError,
)

SLOT = AvailableSlot(
    slot_id=ExternalSlotId("slot-1"),
    provider_id=ExternalProviderId("provider-1"),
    location_id=ExternalLocationId("location-1"),
    start=datetime(2026, 12, 29, 9, tzinfo=UTC),
    end=datetime(2026, 12, 29, 9, 30, tzinfo=UTC),
)
QUERY = AvailabilityQuery(
    provider_id=SLOT.provider_id,
    location_id=SLOT.location_id,
    start=SLOT.start,
    end=SLOT.end,
)
COMMAND = BookingCommand(
    patient_id=ExternalPatientId("patient-1"),
    provider_id=SLOT.provider_id,
    location_id=SLOT.location_id,
    slot_id=SLOT.slot_id,
)


class FakeEHR:
    """Provide one deterministic slot and simulate booking and replay."""

    def __init__(
        self,
        *,
        search_error: EHRSchedulingError | None = None,
        lose_booking_response: bool = False,
    ) -> None:
        self._search_error = search_error
        self._lose_booking_response = lose_booking_response
        self._booking: tuple[str, BookingCommand, AppointmentDetails] | None = None
        self.last_idempotency_key: str | None = None

    def search_availability(
        self, query: AvailabilityQuery
    ) -> tuple[AvailableSlot, ...]:
        """Return the fixture slot when it is free and matches the query."""
        if self._search_error is not None:
            raise self._search_error
        if self._booking is None and query == QUERY:
            return (SLOT,)
        return ()

    def get_slot(self, slot_id: ExternalSlotId) -> SlotDetails:
        """Return the fixture slot in its current booking state."""
        if slot_id != SLOT.slot_id:
            raise EHRResourceNotFound()
        if self._booking is None:
            return SLOT
        return SlotDetails(
            slot_id=SLOT.slot_id,
            provider_id=SLOT.provider_id,
            location_id=SLOT.location_id,
            start=SLOT.start,
            end=SLOT.end,
            status=SlotStatus.UNAVAILABLE,
        )

    def create_appointment(
        self, command: BookingCommand, *, idempotency_key: str
    ) -> BookingResult:
        """Book once and replay the saved appointment for the original request."""
        self.last_idempotency_key = idempotency_key
        if self._booking is not None:
            key, original_command, appointment = self._booking
            if idempotency_key == key:
                if command != original_command:
                    raise EHRIdempotencyConflict()
                return BookingResult(appointment=appointment, replayed=True)
        slot = self.get_slot(command.slot_id)
        if slot.status == SlotStatus.UNAVAILABLE:
            raise EHRBookingConflict()

        appointment = AppointmentDetails(
            appointment_id=ExternalAppointmentId("appointment-1"),
            patient_id=command.patient_id,
            provider_id=slot.provider_id,
            location_id=slot.location_id,
            slot_id=slot.slot_id,
            start=slot.start,
            end=slot.end,
            duration_minutes=30,
            appointment_type_id=command.appointment_type_id,
        )
        self._booking = (idempotency_key, command, appointment)
        if self._lose_booking_response:
            raise EHRBookingOutcomeUnknown()
        return BookingResult(appointment=appointment)

    def get_appointment(
        self, appointment_id: ExternalAppointmentId
    ) -> AppointmentDetails:
        """Look up the confirmed fixture appointment."""
        if self._booking is not None:
            _, _, appointment = self._booking
            if appointment.appointment_id == appointment_id:
                return appointment
        raise EHRResourceNotFound()
