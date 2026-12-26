"""FHIR R4 Appointment create and response schemas for the simulator subset."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mock_ehr.schemas.fhir import FHIRCodeableConcept, FHIRReference

AppointmentStatusInput = Literal["proposed", "booked"]
ParticipantStatus = Literal["accepted", "declined", "tentative", "needs-action"]


class AppointmentParticipantFHIR(BaseModel):
    """FHIR Appointment participant constrained to a referenced actor."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    actor: FHIRReference
    required: Literal["required", "optional", "information-only"] | None = None
    status: ParticipantStatus


class AppointmentCreateFHIR(BaseModel):
    """Supported FHIR Appointment POST body; booking identity comes from references."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    resourceType: Literal["Appointment"]
    status: AppointmentStatusInput
    serviceType: list[FHIRCodeableConcept] | None = None
    appointmentType: FHIRCodeableConcept | None = None
    reasonCode: list[FHIRCodeableConcept] | None = None
    start: datetime | None = None
    end: datetime | None = None
    minutesDuration: int | None = Field(default=None, gt=0)
    slot: list[FHIRReference] = Field(min_length=1, max_length=1)
    participant: list[AppointmentParticipantFHIR] = Field(min_length=3, max_length=3)
    comment: str | None = None

    @model_validator(mode="after")
    def validate_simulator_cardinality(self) -> AppointmentCreateFHIR:
        if (self.start is None) != (self.end is None):
            raise ValueError("start and end must both be supplied or both be omitted")
        if self.start is not None and self.end is not None:
            if self.start.tzinfo is None or self.end.tzinfo is None:
                raise ValueError("start and end must include a timezone")
            if self.end <= self.start:
                raise ValueError("end must be later than start")

        actor_types: list[str] = []
        for participant in self.participant:
            if participant.status != "accepted":
                raise ValueError("all simulator appointment participants must accept")
            parts = [
                part
                for part in participant.actor.reference.strip("/").split("/")
                if part
            ]
            if len(parts) < 2 or parts[-2] not in {
                "Patient",
                "Practitioner",
                "Location",
            }:
                raise ValueError(
                    "participant actor must reference Patient, Practitioner, "
                    "or Location"
                )
            actor_types.append(parts[-2])

        if sorted(actor_types) != ["Location", "Patient", "Practitioner"]:
            raise ValueError(
                "the simulator requires exactly one Patient, Practitioner, and "
                "Location participant"
            )
        return self


class AppointmentFHIR(BaseModel):
    """FHIR R4 Appointment response shape returned by this simulator."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    resourceType: Literal["Appointment"] = "Appointment"
    id: str
    status: Literal["booked"]
    serviceType: list[FHIRCodeableConcept] | None = None
    appointmentType: FHIRCodeableConcept | None = None
    reasonCode: list[FHIRCodeableConcept] | None = None
    start: datetime
    end: datetime
    minutesDuration: int = Field(gt=0)
    created: datetime
    slot: list[FHIRReference]
    participant: list[AppointmentParticipantFHIR]
    comment: str | None = None
