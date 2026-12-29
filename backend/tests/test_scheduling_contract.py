"""Behavior expected of scheduling ports as exercised by an in-memory EHR."""

from dataclasses import replace

import pytest

from app.modules.scheduling.domain import (
    ExternalAppointmentId,
    ExternalProviderId,
    ExternalSlotId,
    SlotStatus,
)
from app.modules.scheduling.errors import (
    EHRBookingConflict,
    EHRBookingOutcomeUnknown,
    EHRContractError,
    EHRIdempotencyConflict,
    EHRResourceNotFound,
    EHRTemporarilyUnavailable,
)
from app.modules.scheduling.ports import EHRSchedulingPort
from tests.scheduling_fake import COMMAND, QUERY, SLOT, FakeEHR


@pytest.fixture
def port() -> EHRSchedulingPort:
    """Give each contract test a fresh EHR with one available slot."""
    return FakeEHR()


def test_search_and_retrieve_available_slot(port: EHRSchedulingPort) -> None:
    assert port.search_availability(QUERY) == (SLOT,)
    assert port.get_slot(SLOT.slot_id) == SLOT


def test_search_with_no_matches(port: EHRSchedulingPort) -> None:
    query = replace(QUERY, provider_id=ExternalProviderId("unknown-provider"))

    assert port.search_availability(query) == ()


def test_confirmed_booking_can_be_retrieved_and_replayed(
    port: EHRSchedulingPort,
) -> None:
    initial = port.create_appointment(COMMAND, idempotency_key="booking-1")
    appointment = initial.appointment

    assert initial.replayed is False
    assert appointment.patient_id == COMMAND.patient_id
    assert appointment.provider_id == COMMAND.provider_id
    assert appointment.location_id == COMMAND.location_id
    assert appointment.slot_id == COMMAND.slot_id
    assert (appointment.start, appointment.end) == (SLOT.start, SLOT.end)
    assert port.get_appointment(appointment.appointment_id) == appointment
    assert port.get_slot(SLOT.slot_id).status == SlotStatus.UNAVAILABLE
    assert port.search_availability(QUERY) == ()

    replay = port.create_appointment(COMMAND, idempotency_key="booking-1")
    assert replay.replayed is True
    assert replay.appointment == appointment


def test_booking_conflicts_after_slot_is_taken(port: EHRSchedulingPort) -> None:
    port.create_appointment(COMMAND, idempotency_key="booking-1")

    with pytest.raises(EHRBookingConflict):
        port.create_appointment(COMMAND, idempotency_key="booking-2")


def test_changed_command_conflicts_with_an_existing_key(
    port: EHRSchedulingPort,
) -> None:
    port.create_appointment(COMMAND, idempotency_key="booking-1")
    changed = replace(COMMAND, slot_id=ExternalSlotId("other-slot"))

    with pytest.raises(EHRIdempotencyConflict):
        port.create_appointment(changed, idempotency_key="booking-1")


def test_missing_slot_and_appointment_raise_typed_errors(
    port: EHRSchedulingPort,
) -> None:
    with pytest.raises(EHRResourceNotFound):
        port.get_slot(ExternalSlotId("missing-slot"))
    with pytest.raises(EHRResourceNotFound):
        port.get_appointment(ExternalAppointmentId("missing-appointment"))


def test_temporary_failure_is_distinct_from_empty_availability() -> None:
    port: EHRSchedulingPort = FakeEHR(search_error=EHRTemporarilyUnavailable())

    with pytest.raises(EHRTemporarilyUnavailable):
        port.search_availability(QUERY)


def test_unknown_outcome_can_be_recovered_with_original_request() -> None:
    port: EHRSchedulingPort = FakeEHR(lose_booking_response=True)
    key = "booking-1"

    with pytest.raises(EHRBookingOutcomeUnknown):
        port.create_appointment(COMMAND, idempotency_key=key)

    assert port.get_slot(COMMAND.slot_id).status == SlotStatus.UNAVAILABLE
    replay = port.create_appointment(COMMAND, idempotency_key=key)
    assert replay.replayed is True
    assert port.get_appointment(replay.appointment.appointment_id) == replay.appointment


def test_invalid_upstream_response_raises_contract_error() -> None:
    port: EHRSchedulingPort = FakeEHR(search_error=EHRContractError())

    with pytest.raises(EHRContractError):
        port.search_availability(QUERY)
