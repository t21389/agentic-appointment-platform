"""FHIR R4 response helpers for the read-only resource foundation."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class FHIRCoding(BaseModel):
    model_config = ConfigDict(extra="allow")

    system: str | None = None
    version: str | None = None
    code: str | None = None
    display: str | None = None


class FHIRCodeableConcept(BaseModel):
    model_config = ConfigDict(extra="allow")

    coding: list[FHIRCoding] = Field(default_factory=list)
    text: str | None = None


class FHIRReference(BaseModel):
    model_config = ConfigDict(extra="allow")

    reference: str
    display: str | None = None


class FHIRPeriod(BaseModel):
    model_config = ConfigDict(extra="allow")

    start: datetime | None = None
    end: datetime | None = None


class ScheduleFHIR(BaseModel):
    model_config = ConfigDict(extra="allow")

    resourceType: Literal["Schedule"] = "Schedule"
    id: str
    active: bool
    serviceCategory: list[FHIRCodeableConcept] | None = None
    serviceType: list[FHIRCodeableConcept] | None = None
    specialty: list[FHIRCodeableConcept] | None = None
    actor: list[FHIRReference]
    planningHorizon: FHIRPeriod


class SlotFHIR(BaseModel):
    model_config = ConfigDict(extra="allow")

    resourceType: Literal["Slot"] = "Slot"
    id: str
    schedule: FHIRReference
    status: Literal[
        "busy",
        "free",
        "busy-unavailable",
        "busy-tentative",
        "entered-in-error",
    ]
    start: datetime
    end: datetime
    appointmentType: list[FHIRCodeableConcept] | None = None


def identifier(system: str, value: str) -> list[dict[str, str]]:
    return [{"system": system, "value": value}]


def human_name(given: str, family: str) -> list[dict[str, object]]:
    return [{"use": "official", "family": family, "given": [given]}]


def patient_resource(patient: Any) -> dict[str, object]:
    return {
        "resourceType": "Patient",
        "id": patient.fhir_id,
        "identifier": identifier(patient.identifier_system, patient.identifier_value),
        "active": patient.active,
        "name": human_name(patient.given_name, patient.family_name),
        "gender": patient.gender,
        "birthDate": patient.birth_date,
    }


def practitioner_resource(practitioner: Any) -> dict[str, object]:
    return {
        "resourceType": "Practitioner",
        "id": practitioner.fhir_id,
        "identifier": identifier(
            practitioner.identifier_system,
            practitioner.identifier_value,
        ),
        "active": practitioner.active,
        "name": human_name(practitioner.given_name, practitioner.family_name),
    }


def organization_resource(organization: Any) -> dict[str, object]:
    return {
        "resourceType": "Organization",
        "id": organization.fhir_id,
        "active": organization.active,
        "type": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/organization-type",
                        "code": "prov",
                        "display": "Healthcare Provider",
                    }
                ]
            }
        ],
        "name": organization.name,
    }


def location_resource(location: Any) -> dict[str, object]:
    return {
        "resourceType": "Location",
        "id": location.fhir_id,
        "status": location.status,
        "name": location.name,
        "mode": "instance",
        "address": location.address,
        "managingOrganization": {
            "reference": f"Organization/{location.organization.fhir_id}"
        },
    }


def schedule_resource(schedule: Any) -> dict[str, object]:
    """Serialize a Schedule and its supported actor references to FHIR JSON."""
    actors = []
    for actor in schedule.actors:
        if actor.practitioner is not None:
            actors.append({"reference": f"Practitioner/{actor.practitioner.fhir_id}"})
        elif actor.location is not None:
            actors.append({"reference": f"Location/{actor.location.fhir_id}"})

    resource = {
        "resourceType": "Schedule",
        "id": schedule.fhir_id,
        "active": schedule.active,
        "serviceCategory": schedule.service_category,
        "serviceType": schedule.service_type,
        "specialty": schedule.specialty,
        "actor": actors,
        "planningHorizon": {
            "start": schedule.planning_start,
            "end": schedule.planning_end,
        },
    }
    return {key: value for key, value in resource.items() if value is not None}


def slot_resource(slot: Any) -> dict[str, object]:
    """Serialize a Slot to FHIR JSON without booking semantics."""
    resource = {
        "resourceType": "Slot",
        "id": slot.fhir_id,
        "schedule": {"reference": f"Schedule/{slot.schedule.fhir_id}"},
        "status": slot.status,
        "start": slot.start_at,
        "end": slot.end_at,
        "appointmentType": slot.appointment_type,
    }
    return {key: value for key, value in resource.items() if value is not None}
