"""Tenant-scoped read-only FHIR resource persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from mock_ehr.core.database import Base


class TimestampMixin:
    """Timezone-aware creation and update timestamps."""

    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Tenant(TimestampMixin, Base):
    __tablename__ = "tenant"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)

    organizations: Mapped[list[Organization]] = relationship(back_populates="tenant")
    practitioners: Mapped[list[Practitioner]] = relationship(back_populates="tenant")
    locations: Mapped[list[Location]] = relationship(back_populates="tenant")
    patients: Mapped[list[Patient]] = relationship(back_populates="tenant")


class Organization(TimestampMixin, Base):
    __tablename__ = "organization"
    __table_args__ = (
        Index("ix_organization_tenant_id", "tenant_id"),
        Index("ix_organization_tenant_name", "tenant_id", "name"),
        UniqueConstraint("tenant_id", "fhir_id", name="uq_organization_tenant_fhir_id"),
        UniqueConstraint("tenant_id", "id", name="uq_organization_tenant_id_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="organizations")
    locations: Mapped[list[Location]] = relationship(
        back_populates="organization",
        foreign_keys="Location.organization_id",
        primaryjoin="Organization.id == Location.organization_id",
    )


class Practitioner(TimestampMixin, Base):
    __tablename__ = "practitioner"
    __table_args__ = (
        Index("ix_practitioner_tenant_id", "tenant_id"),
        Index("ix_practitioner_tenant_name", "tenant_id", "family_name", "given_name"),
        Index("ix_practitioner_tenant_identifier", "tenant_id", "identifier_value"),
        UniqueConstraint("tenant_id", "fhir_id", name="uq_practitioner_tenant_fhir_id"),
        UniqueConstraint(
            "tenant_id",
            "identifier_system",
            "identifier_value",
            name="uq_practitioner_tenant_identifier",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_practitioner_tenant_id_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    identifier_system: Mapped[str] = mapped_column(String(500), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(100), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="practitioners")


class Location(TimestampMixin, Base):
    __tablename__ = "location"
    __table_args__ = (
        Index("ix_location_tenant_id", "tenant_id"),
        Index("ix_location_tenant_name", "tenant_id", "name"),
        Index("ix_location_tenant_status", "tenant_id", "status"),
        CheckConstraint(
            "status IN ('active', 'suspended', 'inactive')",
            name="ck_location_status",
        ),
        UniqueConstraint("tenant_id", "fhir_id", name="uq_location_tenant_fhir_id"),
        UniqueConstraint("tenant_id", "id", name="uq_location_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "organization_id"],
            ["organization.tenant_id", "organization.id"],
            ondelete="RESTRICT",
            name="fk_location_organization_tenant",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="locations")
    organization: Mapped[Organization] = relationship(
        back_populates="locations",
        foreign_keys=[organization_id],
        primaryjoin="Organization.id == Location.organization_id",
    )


class Patient(TimestampMixin, Base):
    __tablename__ = "patient"
    __table_args__ = (
        Index("ix_patient_tenant_id", "tenant_id"),
        Index("ix_patient_tenant_identifier", "tenant_id", "identifier_value"),
        Index("ix_patient_tenant_name", "tenant_id", "family_name", "given_name"),
        CheckConstraint(
            "gender IS NULL OR gender IN ('male', 'female', 'other', 'unknown')",
            name="ck_patient_gender",
        ),
        UniqueConstraint("tenant_id", "fhir_id", name="uq_patient_tenant_fhir_id"),
        UniqueConstraint(
            "tenant_id",
            "identifier_system",
            "identifier_value",
            name="uq_patient_tenant_identifier",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    identifier_system: Mapped[str] = mapped_column(String(500), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(100), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    birth_date: Mapped[str | None] = mapped_column(String(10), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="patients")


class Schedule(TimestampMixin, Base):
    """Tenant-scoped FHIR Schedule with Practitioner and Location actors."""

    __tablename__ = "schedule"
    __table_args__ = (
        UniqueConstraint("tenant_id", "fhir_id", name="uq_schedule_tenant_fhir_id"),
        UniqueConstraint("tenant_id", "id", name="uq_schedule_tenant_id_id"),
        CheckConstraint(
            "planning_end > planning_start",
            name="ck_schedule_planning_horizon",
        ),
        Index("ix_schedule_tenant_id", "tenant_id"),
        Index("ix_schedule_tenant_active", "tenant_id", "active"),
        Index(
            "ix_schedule_planning_horizon",
            "tenant_id",
            "planning_start",
            "planning_end",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    service_category: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    service_type: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    specialty: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    planning_start: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    planning_end: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    actors: Mapped[list[ScheduleActor]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        order_by="ScheduleActor.actor_order",
        foreign_keys="ScheduleActor.schedule_id",
        primaryjoin="Schedule.id == ScheduleActor.schedule_id",
    )
    slots: Mapped[list[Slot]] = relationship(
        back_populates="schedule",
        foreign_keys="Slot.schedule_id",
        primaryjoin="Schedule.id == Slot.schedule_id",
    )


class ScheduleActor(Base):
    """FHIR Schedule.actor association restricted to Practitioner or Location."""

    __tablename__ = "schedule_actor"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "schedule_id"],
            ["schedule.tenant_id", "schedule.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_schedule_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "practitioner_id"],
            ["practitioner.tenant_id", "practitioner.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_practitioner_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["location.tenant_id", "location.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_location_tenant",
        ),
        CheckConstraint(
            "(practitioner_id IS NOT NULL AND location_id IS NULL) OR "
            "(practitioner_id IS NULL AND location_id IS NOT NULL)",
            name="ck_schedule_actor_exactly_one_reference",
        ),
        UniqueConstraint("schedule_id", "actor_order", name="uq_schedule_actor_order"),
        Index("ix_schedule_actor_tenant_practitioner", "tenant_id", "practitioner_id"),
        Index("ix_schedule_actor_tenant_location", "tenant_id", "location_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    schedule_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_order: Mapped[int] = mapped_column(nullable=False)
    practitioner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    location_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))

    schedule: Mapped[Schedule] = relationship(
        back_populates="actors",
        foreign_keys=[schedule_id],
        primaryjoin="Schedule.id == ScheduleActor.schedule_id",
    )
    practitioner: Mapped[Practitioner | None] = relationship(
        foreign_keys=[practitioner_id],
        primaryjoin="Practitioner.id == ScheduleActor.practitioner_id",
    )
    location: Mapped[Location | None] = relationship(
        foreign_keys=[location_id],
        primaryjoin="Location.id == ScheduleActor.location_id",
    )


class Slot(TimestampMixin, Base):
    """Tenant-scoped FHIR Slot; no booking/reservation behavior is implemented."""

    __tablename__ = "slot"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "schedule_id"],
            ["schedule.tenant_id", "schedule.id"],
            ondelete="RESTRICT",
            name="fk_slot_schedule_tenant",
        ),
        UniqueConstraint("tenant_id", "fhir_id", name="uq_slot_tenant_fhir_id"),
        CheckConstraint("end_at > start_at", name="ck_slot_end_after_start"),
        CheckConstraint(
            "status IN ('busy', 'free', 'busy-unavailable', "
            "'busy-tentative', 'entered-in-error')",
            name="ck_slot_status",
        ),
        Index("ix_slot_tenant_schedule", "tenant_id", "schedule_id"),
        Index("ix_slot_tenant_status_start", "tenant_id", "status", "start_at"),
        Index("ix_slot_tenant_schedule_start", "tenant_id", "schedule_id", "start_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    fhir_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    schedule_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    start_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    appointment_type: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)

    schedule: Mapped[Schedule] = relationship(
        back_populates="slots",
        foreign_keys=[schedule_id],
        primaryjoin="Schedule.id == Slot.schedule_id",
    )
