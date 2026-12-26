"""Add tenant-safe FHIR Schedule and Slot resources.

Revision ID: 0003scheduleslots
Revises: 0002readresources
Create Date: 2026-12-25
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0003scheduleslots"
down_revision: str | None = "0002readresources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_organization_tenant_id_id", "organization", ["tenant_id", "id"]
    )
    op.create_unique_constraint(
        "uq_practitioner_tenant_id_id", "practitioner", ["tenant_id", "id"]
    )
    op.create_unique_constraint(
        "uq_location_tenant_id_id", "location", ["tenant_id", "id"]
    )
    op.create_foreign_key(
        "fk_location_organization_tenant",
        "location",
        "organization",
        ["tenant_id", "organization_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "schedule",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("service_category", sa.JSON(), nullable=True),
        sa.Column("service_type", sa.JSON(), nullable=True),
        sa.Column("specialty", sa.JSON(), nullable=True),
        sa.Column("planning_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planning_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "planning_end > planning_start",
            name="ck_schedule_planning_horizon",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "fhir_id", name="uq_schedule_tenant_fhir_id"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_schedule_tenant_id_id"),
    )
    op.create_index("ix_schedule_tenant_id", "schedule", ["tenant_id"])
    op.create_index("ix_schedule_tenant_active", "schedule", ["tenant_id", "active"])
    op.create_index(
        "ix_schedule_planning_horizon",
        "schedule",
        ["tenant_id", "planning_start", "planning_end"],
    )

    op.create_table(
        "schedule_actor",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("actor_order", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Uuid(), nullable=True),
        sa.Column("location_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(practitioner_id IS NOT NULL AND location_id IS NULL) OR "
            "(practitioner_id IS NULL AND location_id IS NOT NULL)",
            name="ck_schedule_actor_exactly_one_reference",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "schedule_id"],
            ["schedule.tenant_id", "schedule.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_schedule_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "practitioner_id"],
            ["practitioner.tenant_id", "practitioner.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_practitioner_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["location.tenant_id", "location.id"],
            ondelete="RESTRICT",
            name="fk_schedule_actor_location_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id", "actor_order", name="uq_schedule_actor_order"),
    )
    op.create_index(
        "ix_schedule_actor_tenant_practitioner",
        "schedule_actor",
        ["tenant_id", "practitioner_id"],
    )
    op.create_index(
        "ix_schedule_actor_tenant_location",
        "schedule_actor",
        ["tenant_id", "location_id"],
    )

    op.create_table(
        "slot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("appointment_type", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_at > start_at", name="ck_slot_end_after_start"),
        sa.CheckConstraint(
            "status IN ('busy', 'free', 'busy-unavailable', 'busy-tentative', 'entered-in-error')",
            name="ck_slot_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "schedule_id"],
            ["schedule.tenant_id", "schedule.id"],
            ondelete="RESTRICT",
            name="fk_slot_schedule_tenant",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "fhir_id", name="uq_slot_tenant_fhir_id"),
    )
    op.create_index("ix_slot_tenant_schedule", "slot", ["tenant_id", "schedule_id"])
    op.create_index(
        "ix_slot_tenant_status_start", "slot", ["tenant_id", "status", "start_at"]
    )
    op.create_index(
        "ix_slot_tenant_schedule_start",
        "slot",
        ["tenant_id", "schedule_id", "start_at"],
    )


def downgrade() -> None:
    op.drop_table("slot")
    op.drop_table("schedule_actor")
    op.drop_table("schedule")
    op.drop_constraint(
        "fk_location_organization_tenant", "location", type_="foreignkey"
    )
    op.drop_constraint("uq_location_tenant_id_id", "location", type_="unique")
    op.drop_constraint(
        "uq_practitioner_tenant_id_id", "practitioner", type_="unique"
    )
    op.drop_constraint(
        "uq_organization_tenant_id_id", "organization", type_="unique"
    )
