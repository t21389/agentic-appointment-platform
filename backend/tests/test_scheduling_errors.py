"""Checks for scheduling error classification and safe messages."""

import pytest

from app.modules.scheduling.errors import (
    EHRBookingConflict,
    EHRBookingOutcomeUnknown,
    EHRContractError,
    EHRIdempotencyConflict,
    EHRInvalidRequest,
    EHRResourceNotFound,
    EHRSchedulingError,
    EHRTemporarilyUnavailable,
)


@pytest.mark.parametrize(
    ("error_type", "message"),
    [
        (EHRInvalidRequest, "The EHR scheduling request is invalid."),
        (EHRResourceNotFound, "The EHR scheduling resource was not found."),
        (EHRBookingConflict, "The EHR rejected the booking because of a conflict."),
        (
            EHRIdempotencyConflict,
            "The booking key is already associated with a different request.",
        ),
        (
            EHRTemporarilyUnavailable,
            "The EHR scheduling service is temporarily unavailable.",
        ),
        (EHRBookingOutcomeUnknown, "The EHR booking outcome could not be confirmed."),
        (EHRContractError, "The EHR returned an invalid scheduling response."),
    ],
)
def test_errors_are_individually_catchable_with_safe_messages(
    error_type: type[EHRSchedulingError], message: str
) -> None:
    assert issubclass(error_type, EHRSchedulingError)
    with pytest.raises(error_type) as caught:
        raise error_type()

    assert type(caught.value) is error_type
    assert str(caught.value) == message
    assert caught.value.args == (message,)
    assert vars(caught.value) == {}

    with pytest.raises(TypeError):
        error_type(payload="sensitive external data")  # type: ignore[call-arg]


def test_unknown_outcome_is_distinct_from_a_definite_conflict() -> None:
    with pytest.raises(EHRBookingOutcomeUnknown):
        try:
            raise EHRBookingOutcomeUnknown()
        except EHRBookingConflict:
            pytest.fail("An uncertain booking was caught as a definite conflict")
