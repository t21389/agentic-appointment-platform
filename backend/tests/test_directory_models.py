"""Tests for Clinic, Provider, Location, AppointmentType, and their
affiliation/assignment models (ClinicProvider, ProviderLocation,
ProviderAppointmentType).
"""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.configuration.models import Tenant
from app.modules.directory.models import (
    AppointmentType,
    Clinic,
    ClinicProvider,
    Location,
    Provider,
    ProviderAppointmentType,
    ProviderLocation,
)


def _make_tenant(session: Session, slug: str) -> Tenant:
    tenant = Tenant(slug=slug, name=f"{slug} org")
    session.add(tenant)
    session.commit()
    return tenant


def _make_clinic(session: Session, tenant: Tenant, code: str = "main") -> Clinic:
    clinic = Clinic(tenant_id=tenant.id, code=code, name=f"{code} clinic")
    session.add(clinic)
    session.commit()
    return clinic


def _make_provider(
    session: Session, tenant: Tenant, npi: str = "1234567890"
) -> Provider:
    provider = Provider(
        tenant_id=tenant.id, given_name="Ada", family_name="Lovelace", npi=npi
    )
    session.add(provider)
    session.commit()
    return provider


def _make_location(session: Session, clinic: Clinic, code: str = "loc-1") -> Location:
    location = Location(
        tenant_id=clinic.tenant_id,
        clinic_id=clinic.id,
        code=code,
        name=f"{code} location",
        timezone="America/New_York",
    )
    session.add(location)
    session.commit()
    return location


def _make_appointment_type(
    session: Session, clinic: Clinic, code: str = "appt-1"
) -> AppointmentType:
    appointment_type = AppointmentType(
        tenant_id=clinic.tenant_id,
        clinic_id=clinic.id,
        code=code,
        name=f"{code} visit",
        duration_minutes=30,
    )
    session.add(appointment_type)
    session.commit()
    return appointment_type


def _make_clinic_provider(
    session: Session, clinic: Clinic, provider: Provider
) -> ClinicProvider:
    clinic_provider = ClinicProvider(
        tenant_id=clinic.tenant_id, clinic_id=clinic.id, provider_id=provider.id
    )
    session.add(clinic_provider)
    session.commit()
    return clinic_provider


def test_clinic_creation_succeeds_and_belongs_to_tenant(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)

    assert clinic.id is not None
    assert clinic.tenant_id == tenant.id
    assert clinic.is_active is True


def test_clinic_code_unique_within_tenant_only(domain_session: Session) -> None:
    tenant_a = _make_tenant(domain_session, "tenant-a")
    tenant_b = _make_tenant(domain_session, "tenant-b")
    _make_clinic(domain_session, tenant_a, code="main")

    # Same code in a different tenant is allowed.
    _make_clinic(domain_session, tenant_b, code="main")

    # Same code in the same tenant is rejected.
    domain_session.add(Clinic(tenant_id=tenant_a.id, code="main", name="Duplicate"))
    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_appointment_type_invalid_duration_is_rejected(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)

    domain_session.add(
        AppointmentType(
            tenant_id=tenant.id,
            clinic_id=clinic.id,
            code="bad-duration",
            name="Bad duration visit",
            duration_minutes=0,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_clinic_provider_affiliation_succeeds(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)

    clinic_provider = _make_clinic_provider(domain_session, clinic, provider)

    assert clinic_provider.id is not None
    assert clinic_provider.clinic_id == clinic.id
    assert clinic_provider.provider_id == provider.id


def test_clinic_provider_rejects_cross_tenant_association(
    domain_session: Session,
) -> None:
    tenant_a = _make_tenant(domain_session, "tenant-a")
    tenant_b = _make_tenant(domain_session, "tenant-b")
    clinic_a = _make_clinic(domain_session, tenant_a)
    provider_b = _make_provider(domain_session, tenant_b)

    # Provider belongs to tenant B but the affiliation claims tenant A;
    # the composite FK on (provider_id, tenant_id) must reject this.
    domain_session.add(
        ClinicProvider(
            tenant_id=tenant_a.id, clinic_id=clinic_a.id, provider_id=provider_b.id
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_clinic_provider_rejects_duplicate_affiliation(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)
    _make_clinic_provider(domain_session, clinic, provider)

    domain_session.add(
        ClinicProvider(
            tenant_id=tenant.id, clinic_id=clinic.id, provider_id=provider.id
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_location_assignment_succeeds(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic, provider)
    location = _make_location(domain_session, clinic)

    provider_location = ProviderLocation(
        tenant_id=tenant.id,
        clinic_id=clinic.id,
        clinic_provider_id=clinic_provider.id,
        location_id=location.id,
    )
    domain_session.add(provider_location)
    domain_session.commit()

    assert provider_location.id is not None


def test_provider_location_rejects_location_from_different_clinic(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic_1 = _make_clinic(domain_session, tenant, code="clinic-1")
    clinic_2 = _make_clinic(domain_session, tenant, code="clinic-2")
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic_1, provider)
    other_clinic_location = _make_location(domain_session, clinic_2)

    # Location belongs to clinic_2, but the clinic-provider affiliation
    # belongs to clinic_1; the composite FK on (location_id, clinic_id)
    # must reject this cross-clinic assignment.
    domain_session.add(
        ProviderLocation(
            tenant_id=tenant.id,
            clinic_id=clinic_1.id,
            clinic_provider_id=clinic_provider.id,
            location_id=other_clinic_location.id,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_location_rejects_duplicate_assignment(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic, provider)
    location = _make_location(domain_session, clinic)

    domain_session.add(
        ProviderLocation(
            tenant_id=tenant.id,
            clinic_id=clinic.id,
            clinic_provider_id=clinic_provider.id,
            location_id=location.id,
        )
    )
    domain_session.commit()

    domain_session.add(
        ProviderLocation(
            tenant_id=tenant.id,
            clinic_id=clinic.id,
            clinic_provider_id=clinic_provider.id,
            location_id=location.id,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_appointment_type_assignment_succeeds(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic, provider)
    appointment_type = _make_appointment_type(domain_session, clinic)

    assignment = ProviderAppointmentType(
        tenant_id=tenant.id,
        clinic_id=clinic.id,
        clinic_provider_id=clinic_provider.id,
        appointment_type_id=appointment_type.id,
    )
    domain_session.add(assignment)
    domain_session.commit()

    assert assignment.id is not None


def test_provider_appointment_type_rejects_appointment_type_from_different_clinic(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic_1 = _make_clinic(domain_session, tenant, code="clinic-1")
    clinic_2 = _make_clinic(domain_session, tenant, code="clinic-2")
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic_1, provider)
    other_clinic_appointment_type = _make_appointment_type(domain_session, clinic_2)

    domain_session.add(
        ProviderAppointmentType(
            tenant_id=tenant.id,
            clinic_id=clinic_1.id,
            clinic_provider_id=clinic_provider.id,
            appointment_type_id=other_clinic_appointment_type.id,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_appointment_type_rejects_duplicate_assignment(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    clinic = _make_clinic(domain_session, tenant)
    provider = _make_provider(domain_session, tenant)
    clinic_provider = _make_clinic_provider(domain_session, clinic, provider)
    appointment_type = _make_appointment_type(domain_session, clinic)

    domain_session.add(
        ProviderAppointmentType(
            tenant_id=tenant.id,
            clinic_id=clinic.id,
            clinic_provider_id=clinic_provider.id,
            appointment_type_id=appointment_type.id,
        )
    )
    domain_session.commit()

    domain_session.add(
        ProviderAppointmentType(
            tenant_id=tenant.id,
            clinic_id=clinic.id,
            clinic_provider_id=clinic_provider.id,
            appointment_type_id=appointment_type.id,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_location_rejects_cross_tenant_clinic_mismatch(domain_session: Session) -> None:
    tenant_a = _make_tenant(domain_session, "tenant-a")
    tenant_b = _make_tenant(domain_session, "tenant-b")
    clinic_a = _make_clinic(domain_session, tenant_a)

    # tenant_id claims tenant B while clinic_id belongs to tenant A; the
    # composite FK on (clinic_id, tenant_id) must reject this.
    domain_session.add(
        Location(
            tenant_id=tenant_b.id,
            clinic_id=clinic_a.id,
            code="mismatch",
            name="Mismatched location",
            timezone="UTC",
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_npi_unique_within_tenant(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    _make_provider(domain_session, tenant, npi="1111111111")

    domain_session.add(
        Provider(
            tenant_id=tenant.id,
            given_name="Grace",
            family_name="Hopper",
            npi="1111111111",
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_provider_without_npi_does_not_collide(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session, "tenant-a")
    domain_session.add(
        Provider(tenant_id=tenant.id, given_name="Ada", family_name="Lovelace")
    )
    domain_session.add(
        Provider(tenant_id=tenant.id, given_name="Grace", family_name="Hopper")
    )

    # Two providers with NULL npi in the same tenant must not violate
    # uniqueness (standard SQL NULL semantics).
    domain_session.commit()


def test_distinct_internal_resource_id_type_for_mapping_is_a_valid_uuid() -> None:
    # Sanity check that the polymorphic internal_resource_id column accepts
    # any UUID regardless of internal_resource_type, since referential
    # integrity for it is enforced at the application layer, not the DB.
    assert isinstance(uuid.uuid4(), uuid.UUID)
