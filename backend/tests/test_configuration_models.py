"""Tests for Tenant, EHRIntegration, and ExternalResourceMapping models."""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.configuration.models import (
    EHRIntegration,
    ExternalResourceMapping,
    InternalResourceType,
    Tenant,
)


def _make_tenant(session: Session, slug: str = "demo-clinic") -> Tenant:
    tenant = Tenant(slug=slug, name="Demo Clinic Group")
    session.add(tenant)
    session.commit()
    return tenant


def _make_ehr_integration(session: Session, tenant: Tenant) -> EHRIntegration:
    integration = EHRIntegration(
        tenant_id=tenant.id,
        integration_type="mock-ehr",
        environment="sandbox",
        base_url="https://mock-ehr.internal/api",
        configuration_reference="secrets-manager://mock-ehr/sandbox",
    )
    session.add(integration)
    session.commit()
    return integration


def test_tenant_creation_succeeds(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session)

    assert tenant.id is not None
    assert tenant.status.value == "active"
    assert tenant.created_at is not None
    assert tenant.updated_at is not None


def test_tenant_slug_must_be_globally_unique(domain_session: Session) -> None:
    _make_tenant(domain_session, slug="demo-clinic")
    domain_session.add(Tenant(slug="demo-clinic", name="Another Org"))

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_tenant_blank_name_is_rejected(domain_session: Session) -> None:
    domain_session.add(Tenant(slug="blank-name-org", name="   "))

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_ehr_integration_creation_succeeds(domain_session: Session) -> None:
    tenant = _make_tenant(domain_session)
    integration = _make_ehr_integration(domain_session, tenant)

    assert integration.id is not None
    assert integration.status.value == "inactive"
    # Never stores raw credentials; only an external reference.
    assert "secrets-manager" in integration.configuration_reference


def test_ehr_integration_unique_per_tenant_type_environment(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session)
    _make_ehr_integration(domain_session, tenant)

    duplicate = EHRIntegration(
        tenant_id=tenant.id,
        integration_type="mock-ehr",
        environment="sandbox",
        base_url="https://mock-ehr.internal/api",
    )
    domain_session.add(duplicate)

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_external_resource_mapping_creation_succeeds(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session)
    integration = _make_ehr_integration(domain_session, tenant)

    mapping = ExternalResourceMapping(
        ehr_integration_id=integration.id,
        external_resource_type="patient_appointment",
        external_resource_id="ext-12345",
        internal_resource_type=InternalResourceType.APPOINTMENT_TYPE,
        internal_resource_id=uuid.uuid4(),
    )
    domain_session.add(mapping)
    domain_session.commit()

    assert mapping.id is not None
    assert mapping.status.value == "active"


def test_external_resource_mapping_external_identity_is_unique(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session)
    integration = _make_ehr_integration(domain_session, tenant)
    internal_id = uuid.uuid4()

    domain_session.add(
        ExternalResourceMapping(
            ehr_integration_id=integration.id,
            external_resource_type="provider",
            external_resource_id="ext-provider-1",
            internal_resource_type=InternalResourceType.PROVIDER,
            internal_resource_id=internal_id,
        )
    )
    domain_session.commit()

    # Same external identity mapped to a different internal resource must
    # be rejected: one external record cannot represent two internal ones.
    domain_session.add(
        ExternalResourceMapping(
            ehr_integration_id=integration.id,
            external_resource_type="provider",
            external_resource_id="ext-provider-1",
            internal_resource_type=InternalResourceType.PROVIDER,
            internal_resource_id=uuid.uuid4(),
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()


def test_external_resource_mapping_rejects_duplicate_internal_mapping(
    domain_session: Session,
) -> None:
    tenant = _make_tenant(domain_session)
    integration = _make_ehr_integration(domain_session, tenant)
    internal_id = uuid.uuid4()

    domain_session.add(
        ExternalResourceMapping(
            ehr_integration_id=integration.id,
            external_resource_type="provider",
            external_resource_id="ext-provider-1",
            internal_resource_type=InternalResourceType.PROVIDER,
            internal_resource_id=internal_id,
        )
    )
    domain_session.commit()

    # Same internal resource mapped twice to the same external resource
    # type under the same integration must also be rejected.
    domain_session.add(
        ExternalResourceMapping(
            ehr_integration_id=integration.id,
            external_resource_type="provider",
            external_resource_id="ext-provider-2",
            internal_resource_type=InternalResourceType.PROVIDER,
            internal_resource_id=internal_id,
        )
    )

    with pytest.raises(IntegrityError):
        domain_session.commit()
