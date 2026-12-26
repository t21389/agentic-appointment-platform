"""Tenant, EHR integration, and external resource mapping models.

These models own tenant-level configuration: the tenant itself, its EHR
integration endpoints, and the mapping between internal platform records and
their corresponding external EHR identifiers.
"""

from __future__ import annotations

import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm_mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.directory.models import Clinic, Provider


class TenantStatus(enum.StrEnum):
    """Lifecycle status of a tenant organization.

    A richer status than a boolean ``is_active`` flag is used here because a
    tenant's lifecycle (e.g. trial/billing suspension) is more nuanced than
    the simple on/off deactivation used for operational records below it in
    the hierarchy (clinics, providers, locations, etc.).
    """

    ACTIVE = "active"
    SUSPENDED = "suspended"
    INACTIVE = "inactive"


class EHRIntegrationStatus(enum.StrEnum):
    """Operational status of a configured EHR integration."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"


class InternalResourceType(enum.StrEnum):
    """Internal platform entities that can be mapped to an external EHR id."""

    TENANT = "tenant"
    CLINIC = "clinic"
    PROVIDER = "provider"
    LOCATION = "location"
    APPOINTMENT_TYPE = "appointment_type"


class ExternalMappingStatus(enum.StrEnum):
    """Lifecycle status of an external resource mapping record."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    STALE = "stale"


class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A customer organization that owns clinics, providers, and integrations."""

    __tablename__ = "tenant"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_tenant_name_not_blank"),
        CheckConstraint("length(trim(slug)) > 0", name="ck_tenant_slug_not_blank"),
    )

    slug: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[TenantStatus] = mapped_column(
        SAEnum(TenantStatus, name="tenant_status", native_enum=False, length=20),
        nullable=False,
        default=TenantStatus.ACTIVE,
        server_default=TenantStatus.ACTIVE.value,
    )

    clinics: Mapped[list[Clinic]] = relationship(back_populates="tenant")
    providers: Mapped[list[Provider]] = relationship(back_populates="tenant")
    ehr_integrations: Mapped[list[EHRIntegration]] = relationship(
        back_populates="tenant"
    )


class EHRIntegration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A configured connection to an external EHR system for one tenant.

    Only a reference to externally-stored credentials is kept here (e.g. a
    secrets-manager key or ARN); raw credentials or access tokens must never
    be persisted in this table.
    """

    __tablename__ = "ehr_integration"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "integration_type",
            "environment",
            name="uq_ehr_integration_tenant_type_env",
        ),
        CheckConstraint(
            "length(trim(integration_type)) > 0",
            name="ck_ehr_integration_type_not_blank",
        ),
        CheckConstraint(
            "length(trim(environment)) > 0",
            name="ck_ehr_integration_environment_not_blank",
        ),
        CheckConstraint(
            "length(trim(base_url)) > 0", name="ck_ehr_integration_base_url_not_blank"
        ),
        Index("ix_ehr_integration_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    integration_type: Mapped[str] = mapped_column(String(50), nullable=False)
    environment: Mapped[str] = mapped_column(String(30), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[EHRIntegrationStatus] = mapped_column(
        SAEnum(
            EHRIntegrationStatus,
            name="ehr_integration_status",
            native_enum=False,
            length=20,
        ),
        nullable=False,
        default=EHRIntegrationStatus.INACTIVE,
        server_default=EHRIntegrationStatus.INACTIVE.value,
    )
    configuration_reference: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )

    tenant: Mapped[Tenant] = relationship(back_populates="ehr_integrations")
    external_resource_mappings: Mapped[list[ExternalResourceMapping]] = relationship(
        back_populates="ehr_integration"
    )


class ExternalResourceMapping(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Maps an internal platform record to its external EHR identifier.

    ``internal_resource_id`` is a controlled polymorphic association: a
    normal foreign key cannot target different tables depending on
    ``internal_resource_type``, so referential integrity for the internal
    side is enforced at the application layer rather than the database.
    This is the simplest defensible MVP approach; see the module-level
    documentation in the implementation summary for the accepted trade-offs.
    """

    __tablename__ = "external_resource_mapping"
    __table_args__ = (
        UniqueConstraint(
            "ehr_integration_id",
            "external_resource_type",
            "external_resource_id",
            name="uq_external_mapping_external_identity",
        ),
        UniqueConstraint(
            "ehr_integration_id",
            "internal_resource_type",
            "internal_resource_id",
            "external_resource_type",
            name="uq_external_mapping_internal_identity",
        ),
        CheckConstraint(
            "length(trim(external_resource_type)) > 0",
            name="ck_external_mapping_resource_type_not_blank",
        ),
        CheckConstraint(
            "length(trim(external_resource_id)) > 0",
            name="ck_external_mapping_resource_id_not_blank",
        ),
        Index(
            "ix_external_mapping_internal_resource",
            "internal_resource_type",
            "internal_resource_id",
        ),
        Index("ix_external_mapping_ehr_integration_id", "ehr_integration_id"),
    )

    ehr_integration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ehr_integration.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    external_resource_id: Mapped[str] = mapped_column(String(200), nullable=False)
    internal_resource_type: Mapped[InternalResourceType] = mapped_column(
        SAEnum(
            InternalResourceType,
            name="internal_resource_type",
            native_enum=False,
            length=30,
        ),
        nullable=False,
    )
    internal_resource_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    status: Mapped[ExternalMappingStatus] = mapped_column(
        SAEnum(
            ExternalMappingStatus,
            name="external_mapping_status",
            native_enum=False,
            length=20,
        ),
        nullable=False,
        default=ExternalMappingStatus.ACTIVE,
        server_default=ExternalMappingStatus.ACTIVE.value,
    )

    ehr_integration: Mapped[EHRIntegration] = relationship(
        back_populates="external_resource_mappings"
    )
