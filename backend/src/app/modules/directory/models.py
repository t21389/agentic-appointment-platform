"""Clinic, provider, location, and appointment-type directory models.

Composite foreign keys throughout this module enforce tenant and clinic
consistency at the database level: a child row can only reference a parent
row that shares the same ``tenant_id`` (or ``clinic_id``), because the
foreign key targets a companion unique constraint carrying both columns.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm_mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.configuration.models import Tenant


class Clinic(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A clinic or practice site owned by a tenant."""

    __tablename__ = "clinic"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_clinic_tenant_code"),
        # Composite-FK support target: lets child tables (location,
        # appointment_type, clinic_provider) enforce same-tenant ownership.
        UniqueConstraint("id", "tenant_id", name="uq_clinic_id_tenant_id"),
        CheckConstraint("length(trim(code)) > 0", name="ck_clinic_code_not_blank"),
        CheckConstraint("length(trim(name)) > 0", name="ck_clinic_name_not_blank"),
        Index("ix_clinic_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    tenant: Mapped[Tenant] = relationship(back_populates="clinics")
    locations: Mapped[list[Location]] = relationship(back_populates="clinic")
    appointment_types: Mapped[list[AppointmentType]] = relationship(
        back_populates="clinic"
    )
    clinic_providers: Mapped[list[ClinicProvider]] = relationship(
        back_populates="clinic"
    )


class Provider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A clinical provider (e.g. physician, nurse practitioner) in a tenant."""

    __tablename__ = "provider"
    __table_args__ = (
        # NULLs are not considered duplicates by this constraint on either
        # PostgreSQL or SQLite, so providers without an NPI are unaffected.
        UniqueConstraint("tenant_id", "npi", name="uq_provider_tenant_npi"),
        UniqueConstraint("id", "tenant_id", name="uq_provider_id_tenant_id"),
        CheckConstraint(
            "length(trim(given_name)) > 0", name="ck_provider_given_name_not_blank"
        ),
        CheckConstraint(
            "length(trim(family_name)) > 0", name="ck_provider_family_name_not_blank"
        ),
        Index("ix_provider_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    npi: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    tenant: Mapped[Tenant] = relationship(back_populates="providers")
    clinic_providers: Mapped[list[ClinicProvider]] = relationship(
        back_populates="provider", overlaps="clinic_providers"
    )


class Location(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A physical location belonging to a clinic."""

    __tablename__ = "location"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinic_id", "tenant_id"],
            ["clinic.id", "clinic.tenant_id"],
            name="fk_location_clinic_tenant",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("clinic_id", "code", name="uq_location_clinic_code"),
        # Composite-FK support target for provider_location same-clinic check.
        UniqueConstraint("id", "clinic_id", name="uq_location_id_clinic_id"),
        CheckConstraint("length(trim(code)) > 0", name="ck_location_code_not_blank"),
        CheckConstraint("length(trim(name)) > 0", name="ck_location_name_not_blank"),
        CheckConstraint(
            "length(trim(timezone)) > 0", name="ck_location_timezone_not_blank"
        ),
        Index("ix_location_tenant_id", "tenant_id"),
        Index("ix_location_clinic_id", "clinic_id"),
    )

    # tenant_id has no independent single-column FK: its consistency with the
    # parent clinic's tenant is guaranteed by the composite FK above, which
    # is a stronger guarantee than an isolated FK to tenant.id would be.
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    address_line1: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address_line2: Mapped[str | None] = mapped_column(String(200), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state_province: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    timezone: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    clinic: Mapped[Clinic] = relationship(back_populates="locations")
    provider_locations: Mapped[list[ProviderLocation]] = relationship(
        back_populates="location"
    )


class AppointmentType(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A bookable appointment type offered by a clinic."""

    __tablename__ = "appointment_type"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinic_id", "tenant_id"],
            ["clinic.id", "clinic.tenant_id"],
            name="fk_appointment_type_clinic_tenant",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("clinic_id", "code", name="uq_appointment_type_clinic_code"),
        # Composite-FK support target for provider_appointment_type check.
        UniqueConstraint("id", "clinic_id", name="uq_appointment_type_id_clinic_id"),
        CheckConstraint(
            "length(trim(code)) > 0", name="ck_appointment_type_code_not_blank"
        ),
        CheckConstraint(
            "length(trim(name)) > 0", name="ck_appointment_type_name_not_blank"
        ),
        CheckConstraint(
            "duration_minutes > 0", name="ck_appointment_type_duration_positive"
        ),
        Index("ix_appointment_type_tenant_id", "tenant_id"),
        Index("ix_appointment_type_clinic_id", "clinic_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    duration_minutes: Mapped[int] = mapped_column(nullable=False)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    clinic: Mapped[Clinic] = relationship(back_populates="appointment_types")
    provider_appointment_types: Mapped[list[ProviderAppointmentType]] = relationship(
        back_populates="appointment_type"
    )


class ClinicProvider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Affiliation between a provider and a clinic within one tenant."""

    __tablename__ = "clinic_provider"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinic_id", "tenant_id"],
            ["clinic.id", "clinic.tenant_id"],
            name="fk_clinic_provider_clinic_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["provider_id", "tenant_id"],
            ["provider.id", "provider.tenant_id"],
            name="fk_clinic_provider_provider_tenant",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "clinic_id", "provider_id", name="uq_clinic_provider_clinic_provider"
        ),
        # Composite-FK support targets for provider_location and
        # provider_appointment_type same-clinic/same-tenant checks.
        UniqueConstraint("id", "clinic_id", name="uq_clinic_provider_id_clinic_id"),
        UniqueConstraint("id", "tenant_id", name="uq_clinic_provider_id_tenant_id"),
        Index("ix_clinic_provider_tenant_id", "tenant_id"),
        Index("ix_clinic_provider_clinic_id", "clinic_id"),
        Index("ix_clinic_provider_provider_id", "provider_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    clinic: Mapped[Clinic] = relationship(
        back_populates="clinic_providers", overlaps="clinic_providers"
    )
    provider: Mapped[Provider] = relationship(
        back_populates="clinic_providers", overlaps="clinic,clinic_providers"
    )
    # An explicit ``primaryjoin`` is required here: ProviderLocation has two
    # composite foreign keys that both include ``clinic_provider_id`` (one
    # paired with ``clinic_id``, one with ``tenant_id``), so both constraints
    # equally match a join on ``clinic_provider_id`` alone and SQLAlchemy
    # cannot pick one unambiguously from ``foreign_keys=`` by itself.
    provider_locations: Mapped[list[ProviderLocation]] = relationship(
        back_populates="clinic_provider",
        primaryjoin="ClinicProvider.id == ProviderLocation.clinic_provider_id",
    )
    provider_appointment_types: Mapped[list[ProviderAppointmentType]] = relationship(
        back_populates="clinic_provider",
        primaryjoin=("ClinicProvider.id == ProviderAppointmentType.clinic_provider_id"),
    )


class ProviderLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Assignment of a clinic-provider affiliation to a clinic location."""

    __tablename__ = "provider_location"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinic_provider_id", "clinic_id"],
            ["clinic_provider.id", "clinic_provider.clinic_id"],
            name="fk_provider_location_clinic_provider_clinic",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["clinic_provider_id", "tenant_id"],
            ["clinic_provider.id", "clinic_provider.tenant_id"],
            name="fk_provider_location_clinic_provider_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["location_id", "clinic_id"],
            ["location.id", "location.clinic_id"],
            name="fk_provider_location_location_clinic",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "clinic_provider_id",
            "location_id",
            name="uq_provider_location_clinic_provider_location",
        ),
        Index("ix_provider_location_tenant_id", "tenant_id"),
        Index("ix_provider_location_clinic_id", "clinic_id"),
        Index("ix_provider_location_clinic_provider_id", "clinic_provider_id"),
        Index("ix_provider_location_location_id", "location_id"),
    )

    # tenant_id/clinic_id are denormalized from clinic_provider to let the
    # composite foreign keys above prove, at the database level, that the
    # assigned location belongs to the very same clinic (and tenant) as the
    # clinic-provider affiliation being assigned.
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_provider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    location_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    clinic_provider: Mapped[ClinicProvider] = relationship(
        back_populates="provider_locations",
        primaryjoin="ClinicProvider.id == ProviderLocation.clinic_provider_id",
    )
    location: Mapped[Location] = relationship(back_populates="provider_locations")


class ProviderAppointmentType(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Assignment of a clinic-provider affiliation to an appointment type."""

    __tablename__ = "provider_appointment_type"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinic_provider_id", "clinic_id"],
            ["clinic_provider.id", "clinic_provider.clinic_id"],
            name="fk_provider_appt_type_clinic_provider_clinic",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["clinic_provider_id", "tenant_id"],
            ["clinic_provider.id", "clinic_provider.tenant_id"],
            name="fk_provider_appt_type_clinic_provider_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["appointment_type_id", "clinic_id"],
            ["appointment_type.id", "appointment_type.clinic_id"],
            name="fk_provider_appt_type_appointment_type_clinic",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "clinic_provider_id",
            "appointment_type_id",
            name="uq_provider_appt_type_clinic_provider_appointment_type",
        ),
        Index("ix_provider_appt_type_tenant_id", "tenant_id"),
        Index("ix_provider_appt_type_clinic_id", "clinic_id"),
        Index("ix_provider_appt_type_clinic_provider_id", "clinic_provider_id"),
        Index("ix_provider_appt_type_appointment_type_id", "appointment_type_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    clinic_provider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    appointment_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=true()
    )

    clinic_provider: Mapped[ClinicProvider] = relationship(
        back_populates="provider_appointment_types",
        primaryjoin=("ClinicProvider.id == ProviderAppointmentType.clinic_provider_id"),
    )
    appointment_type: Mapped[AppointmentType] = relationship(
        back_populates="provider_appointment_types"
    )
