"""Structural and return-type checks for the scheduling port."""

from dataclasses import replace

from app.modules.scheduling.domain import (
    AppointmentDetails,
    BookingResult,
    ExternalLocationId,
    SlotDetails,
)
from app.modules.scheduling.ports import EHRSchedulingPort
from tests.scheduling_fake import COMMAND, QUERY, SLOT, FakeEHR


def test_fake_structurally_satisfies_the_port() -> None:
    fake: EHRSchedulingPort = FakeEHR()

    assert EHRSchedulingPort not in type(fake).__mro__
    assert isinstance(fake, EHRSchedulingPort)
    assert not isinstance(object(), EHRSchedulingPort)


def test_availability_returns_tuples() -> None:
    port: EHRSchedulingPort = FakeEHR()

    matches = port.search_availability(QUERY)
    assert isinstance(matches, tuple)
    assert matches == (SLOT,)
    other_location = replace(QUERY, location_id=ExternalLocationId("other-location"))
    assert port.search_availability(other_location) == ()


def test_retrieving_slot_returns_slot_details() -> None:
    port: EHRSchedulingPort = FakeEHR()

    assert isinstance(port.get_slot(SLOT.slot_id), SlotDetails)


def test_booking_and_replay_through_the_port() -> None:
    fake = FakeEHR()
    port: EHRSchedulingPort = fake
    key = "Booking-Key_01"

    result = port.create_appointment(COMMAND, idempotency_key=key)
    assert isinstance(result, BookingResult)
    assert fake.last_idempotency_key == key

    replay = port.create_appointment(replace(COMMAND), idempotency_key=key)
    assert fake.last_idempotency_key == key
    assert replay.replayed is True
    assert replay.appointment == result.appointment

    appointment = port.get_appointment(result.appointment.appointment_id)
    assert isinstance(appointment, AppointmentDetails)
    assert appointment == result.appointment
