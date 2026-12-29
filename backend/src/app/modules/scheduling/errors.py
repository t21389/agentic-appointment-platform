"""Scheduling integration failures with fixed messages safe for logging."""


class EHRSchedulingError(Exception):
    """Base scheduling failure with no external diagnostic data."""

    _message = "The EHR scheduling operation failed."

    def __init__(self) -> None:
        super().__init__(self._message)


class EHRInvalidRequest(EHRSchedulingError):
    """The scheduling request failed validation."""

    _message = "The EHR scheduling request is invalid."


class EHRResourceNotFound(EHRSchedulingError):
    """A requested or referenced scheduling resource could not be found."""

    _message = "The EHR scheduling resource was not found."


class EHRBookingConflict(EHRSchedulingError):
    """The EHR definitively rejected the booking due to a conflict."""

    _message = "The EHR rejected the booking because of a conflict."


class EHRIdempotencyConflict(EHRSchedulingError):
    """The idempotency key is already associated with a different command."""

    _message = "The booking key is already associated with a different request."


class EHRTemporarilyUnavailable(EHRSchedulingError):
    """A transient failure occurred and the operation cannot have committed."""

    _message = "The EHR scheduling service is temporarily unavailable."


class EHRBookingOutcomeUnknown(EHRSchedulingError):
    """The booking may have committed, and its outcome is unconfirmed.

    The caller must retain the original command and idempotency key for
    recovery and leave the booking outcome unresolved.
    """

    _message = "The EHR booking outcome could not be confirmed."


class EHRContractError(EHRSchedulingError):
    """An upstream response violated the expected scheduling contract.

    Use EHRBookingOutcomeUnknown when that leaves a booking commit uncertain.
    """

    _message = "The EHR returned an invalid scheduling response."
