"""Add transactional FHIR Appointment and idempotency persistence.

Revision ID: 0004appointments
Revises: 0003scheduleslots
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0004appointments"
down_revision: str | None = "0003scheduleslots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_patient_tenant_id_id", "patient", ["tenant_id", "id"]
    )
    op.create_unique_constraint("uq_slot_tenant_id_id", "slot", ["tenant_id", "id"])

    op.create_table(
        "appointment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("practitioner_id", sa.Uuid(), nullable=False),
        sa.Column("location_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("service_type", sa.JSON(), nullable=True),
        sa.Column("appointment_type", sa.JSON(), nullable=True),
        sa.Column("reason_code", sa.JSON(), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minutes_duration", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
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
        sa.CheckConstraint("status = 'booked'", name="ck_appointment_status_booked"),
        sa.CheckConstraint(
            "end_at > start_at", name="ck_appointment_end_after_start"
        ),
        sa.CheckConstraint(
            "minutes_duration > 0", name="ck_appointment_minutes_positive"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_appointment_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "patient_id"],
            ["patient.tenant_id", "patient.id"],
            name="fk_appointment_patient_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "practitioner_id"],
            ["practitioner.tenant_id", "practitioner.id"],
            name="fk_appointment_practitioner_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "location_id"],
            ["location.tenant_id", "location.id"],
            name="fk_appointment_location_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "slot_id"],
            ["slot.tenant_id", "slot.id"],
            name="fk_appointment_slot_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "fhir_id", name="uq_appointment_tenant_fhir_id"
        ),
        sa.UniqueConstraint(
            "tenant_id", "slot_id", name="uq_appointment_tenant_slot"
        ),
    )
    op.create_index(
        "ix_appointment_tenant_patient", "appointment", ["tenant_id", "patient_id"]
    )
    op.create_index(
        "ix_appointment_tenant_practitioner",
        "appointment",
        ["tenant_id", "practitioner_id"],
    )
    op.create_index(
        "ix_appointment_tenant_start", "appointment", ["tenant_id", "start_at"]
    )

    op.create_table(
        "idempotency_record",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(length=100), nullable=False),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", sa.JSON(), nullable=True),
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
            "(response_status IS NULL AND response_body IS NULL) OR "
            "(response_status BETWEEN 100 AND 599 AND response_body IS NOT NULL)",
            name="ck_idempotency_response_complete",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_idempotency_tenant"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "operation",
            "key",
            name="uq_idempotency_tenant_operation_key",
        ),
    )
    op.create_index(
        "ix_idempotency_tenant_operation",
        "idempotency_record",
        ["tenant_id", "operation"],
    )


def downgrade() -> None:
    op.drop_table("idempotency_record")
    op.drop_table("appointment")
    op.drop_constraint("uq_slot_tenant_id_id", "slot", type_="unique")
    op.drop_constraint("uq_patient_tenant_id_id", "patient", type_="unique")
