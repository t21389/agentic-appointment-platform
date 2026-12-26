"""Idempotent synthetic seed data for Mock EHR Milestone 2A."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from mock_ehr.core.database import SessionFactory
from mock_ehr.domain.tenant import DEMO_TENANT_ID, DEMO_TENANT_SLUG
from mock_ehr.models.resources import (
    Location,
    Organization,
    Patient,
    Practitioner,
    Schedule,
    ScheduleActor,
    Slot,
    Tenant,
)

PATIENT_SYSTEM = "https://demo-clinic.example/fhir/identifier/patient"
PRACTITIONER_SYSTEM = "https://demo-clinic.example/fhir/identifier/practitioner"


def _get_or_create_tenant(session: Session) -> Tenant:
    tenant = session.scalar(select(Tenant).where(Tenant.slug == DEMO_TENANT_SLUG))
    if tenant is None:
        tenant = Tenant(id=DEMO_TENANT_ID, slug=DEMO_TENANT_SLUG)
        session.add(tenant)
        session.flush()
    return tenant


def seed_demo_data(session: Session) -> dict[str, int]:
    """Create deterministic synthetic demo resources, without duplicates."""
    tenant = _get_or_create_tenant(session)

    organization = session.scalar(
        select(Organization).where(
            Organization.tenant_id == tenant.id,
            Organization.fhir_id == "demo-clinic-001",
        )
    )
    if organization is None:
        organization = Organization(
            id=UUID("00000000-0000-4000-8000-000000000101"),
            fhir_id="demo-clinic-001",
            tenant_id=tenant.id,
            active=True,
            name="Demo Clinic",
        )
        session.add(organization)
        session.flush()

    practitioner_specs = [
        ("demo-practitioner-001", "PR-001", "Morgan", "Demo"),
        ("demo-practitioner-002", "PR-002", "Taylor", "Sample"),
    ]
    practitioner_count = 0
    for fhir_id, identifier, given, family in practitioner_specs:
        row = session.scalar(
            select(Practitioner).where(
                Practitioner.tenant_id == tenant.id,
                Practitioner.fhir_id == fhir_id,
            )
        )
        if row is None:
            session.add(
                Practitioner(
                    id=UUID(int=practitioner_count + 201),
                    fhir_id=fhir_id,
                    tenant_id=tenant.id,
                    identifier_system=PRACTITIONER_SYSTEM,
                    identifier_value=identifier,
                    active=True,
                    given_name=given,
                    family_name=family,
                )
            )
        practitioner_count += 1

    location_specs = [
        (
            "demo-location-001",
            "Demo Clinic - Main Location",
            {
                "line": ["100 Demo Avenue"],
                "city": "Demo City",
                "state": "CA",
                "postalCode": "00000",
                "country": "US",
            },
        ),
        (
            "demo-location-002",
            "Demo Clinic - East Location",
            {
                "line": ["200 Example Street"],
                "city": "Demo City",
                "state": "CA",
                "postalCode": "00000",
                "country": "US",
            },
        ),
    ]
    location_count = 0
    for fhir_id, name, address in location_specs:
        row = session.scalar(
            select(Location).where(
                Location.tenant_id == tenant.id,
                Location.fhir_id == fhir_id,
            )
        )
        if row is None:
            session.add(
                Location(
                    id=UUID(int=location_count + 301),
                    fhir_id=fhir_id,
                    tenant_id=tenant.id,
                    organization_id=organization.id,
                    status="active",
                    name=name,
                    address=address,
                )
            )
        location_count += 1

    patient_specs = [
        ("demo-patient-001", "P-001", "Alex", "Example", "unknown", "1988-04-12"),
        ("demo-patient-002", "P-002", "Jordan", "Sample", "unknown", "1992-08-23"),
        ("demo-patient-003", "P-003", "Casey", "Synthetic", "unknown", "1979-11-05"),
    ]
    patient_count = 0
    for fhir_id, identifier, given, family, gender, birth_date in patient_specs:
        row = session.scalar(
            select(Patient).where(
                Patient.tenant_id == tenant.id,
                Patient.fhir_id == fhir_id,
            )
        )
        if row is None:
            session.add(
                Patient(
                    id=UUID(int=patient_count + 401),
                    fhir_id=fhir_id,
                    tenant_id=tenant.id,
                    identifier_system=PATIENT_SYSTEM,
                    identifier_value=identifier,
                    active=True,
                    given_name=given,
                    family_name=family,
                    gender=gender,
                    birth_date=birth_date,
                )
            )
        patient_count += 1

    session.flush()
    practitioners = list(
        session.scalars(
            select(Practitioner)
            .where(Practitioner.tenant_id == tenant.id)
            .order_by(Practitioner.fhir_id)
        ).all()
    )
    locations = list(
        session.scalars(
            select(Location)
            .where(Location.tenant_id == tenant.id)
            .order_by(Location.fhir_id)
        ).all()
    )
    future_dates = [date(2027, 1, day) for day in (4, 5, 6)]
    shifts = [(9, 0), (13, 0), (18, 0)]
    slot_statuses = [
        "free",
        "busy-unavailable",
        "busy-tentative",
        "free",
        "free",
        "busy-unavailable",
        "free",
        "busy-tentative",
        "free",
    ]
    appointment_types = [
        {
            "coding": [
                {
                    "system": "https://demo-clinic.example/fhir/appointment-type",
                    "code": "GENERAL",
                    "display": "General appointment",
                }
            ]
        },
        {
            "coding": [
                {
                    "system": "https://demo-clinic.example/fhir/appointment-type",
                    "code": "FOLLOWUP",
                    "display": "Follow-up appointment",
                }
            ]
        },
        {
            "coding": [
                {
                    "system": "https://demo-clinic.example/fhir/appointment-type",
                    "code": "NEW-PATIENT",
                    "display": "New patient appointment",
                }
            ]
        },
    ]

    schedule_count = 0
    slot_count = 0
    slot_sequence = 0
    horizon_start = datetime(2027, 1, 4, tzinfo=UTC)
    horizon_end = datetime(2027, 1, 7, tzinfo=UTC)
    for practitioner_index, practitioner in enumerate(practitioners):
        for location_index, location in enumerate(locations):
            schedule_index = practitioner_index * len(locations) + location_index
            schedule_id = UUID(int=501 + schedule_index)
            schedule_fhir_id = f"demo-schedule-{schedule_index + 1:03d}"
            schedule = session.scalar(
                select(Schedule).where(
                    Schedule.tenant_id == tenant.id,
                    Schedule.fhir_id == schedule_fhir_id,
                )
            )
            if schedule is None:
                schedule = Schedule(
                    id=schedule_id,
                    fhir_id=schedule_fhir_id,
                    tenant_id=tenant.id,
                    active=True,
                    service_category=[
                        {
                            "coding": [
                                {
                                    "system": "http://terminology.hl7.org/CodeSystem/service-category",
                                    "code": "17",
                                    "display": "General Practice",
                                }
                            ]
                        }
                    ],
                    service_type=[
                        {
                            "coding": [
                                {
                                    "system": "https://demo-clinic.example/fhir/service-type",
                                    "code": "administrative",
                                    "display": "Administrative appointment",
                                }
                            ]
                        }
                    ],
                    specialty=[
                        {
                            "coding": [
                                {
                                    "system": "http://snomed.info/sct",
                                    "code": "394814009",
                                    "display": "General practice",
                                }
                            ]
                        }
                    ],
                    planning_start=horizon_start,
                    planning_end=horizon_end,
                    actors=[
                        ScheduleActor(
                            id=UUID(int=601 + schedule_index * 2),
                            tenant_id=tenant.id,
                            actor_order=0,
                            practitioner_id=practitioner.id,
                        ),
                        ScheduleActor(
                            id=UUID(int=602 + schedule_index * 2),
                            tenant_id=tenant.id,
                            actor_order=1,
                            location_id=location.id,
                        ),
                    ],
                )
                session.add(schedule)
                session.flush()

            schedule_count += 1
            for day_index, slot_date in enumerate(future_dates):
                for shift_index, (hour, minute) in enumerate(shifts):
                    slot_id = (
                        f"demo-slot-{schedule_index + 1:03d}-"
                        f"{day_index + 1:02d}-{shift_index + 1:02d}"
                    )
                    existing_slot = session.scalar(
                        select(Slot).where(
                            Slot.tenant_id == tenant.id,
                            Slot.fhir_id == slot_id,
                        )
                    )
                    if existing_slot is not None:
                        slot_count += 1
                        slot_sequence += 1
                        continue

                    start_at = datetime.combine(
                        slot_date,
                        time(hour, minute),
                        tzinfo=UTC,
                    )
                    status = slot_statuses[day_index * len(shifts) + shift_index]
                    session.add(
                        Slot(
                            id=UUID(int=1001 + schedule_index * 100 + slot_sequence),
                            fhir_id=slot_id,
                            tenant_id=tenant.id,
                            schedule_id=schedule.id,
                            status=status,
                            start_at=start_at,
                            end_at=start_at + timedelta(minutes=30),
                            appointment_type=[
                                appointment_types[
                                    (day_index + shift_index) % len(appointment_types)
                                ]
                            ],
                        )
                    )
                    slot_count += 1
                    slot_sequence += 1

    session.commit()
    return {
        "tenants": 1,
        "organizations": 1,
        "practitioners": len(practitioner_specs),
        "locations": len(location_specs),
        "patients": len(patient_specs),
        "schedules": schedule_count,
        "slots": slot_count,
    }


def seed_database() -> None:
    """CLI entry point for deterministic seed operations."""
    with SessionFactory() as session:
        print(seed_demo_data(session))


if __name__ == "__main__":
    seed_database()
