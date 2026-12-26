"""Create tenant-scoped read-only FHIR resource foundation.

Revision ID: 0002readresources
Revises: 0001mockehr
Create Date: 2026-12-25
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0002readresources"
down_revision: str | None = "0001mockehr"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tenant",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_tenant_slug"),
    )
    op.create_table(
        "organization",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "fhir_id", name="uq_organization_tenant_fhir_id"),
    )
    op.create_index("ix_organization_tenant_id", "organization", ["tenant_id"])
    op.create_index("ix_organization_tenant_name", "organization", ["tenant_id", "name"])

    op.create_table(
        "practitioner",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_system", sa.String(length=500), nullable=False),
        sa.Column("identifier_value", sa.String(length=100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("given_name", sa.String(length=100), nullable=False),
        sa.Column("family_name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "fhir_id", name="uq_practitioner_tenant_fhir_id"),
        sa.UniqueConstraint("tenant_id", "identifier_system", "identifier_value", name="uq_practitioner_tenant_identifier"),
    )
    op.create_index("ix_practitioner_tenant_id", "practitioner", ["tenant_id"])
    op.create_index("ix_practitioner_tenant_name", "practitioner", ["tenant_id", "family_name", "given_name"])
    op.create_index("ix_practitioner_tenant_identifier", "practitioner", ["tenant_id", "identifier_value"])

    op.create_table(
        "location",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'suspended', 'inactive')", name="ck_location_status"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "fhir_id", name="uq_location_tenant_fhir_id"),
    )
    op.create_index("ix_location_tenant_id", "location", ["tenant_id"])
    op.create_index("ix_location_tenant_name", "location", ["tenant_id", "name"])
    op.create_index("ix_location_tenant_status", "location", ["tenant_id", "status"])

    op.create_table(
        "patient",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fhir_id", sa.String(length=64), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_system", sa.String(length=500), nullable=False),
        sa.Column("identifier_value", sa.String(length=100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("given_name", sa.String(length=100), nullable=False),
        sa.Column("family_name", sa.String(length=100), nullable=False),
        sa.Column("gender", sa.String(length=20), nullable=True),
        sa.Column("birth_date", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("gender IS NULL OR gender IN ('male', 'female', 'other', 'unknown')", name="ck_patient_gender"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "fhir_id", name="uq_patient_tenant_fhir_id"),
        sa.UniqueConstraint("tenant_id", "identifier_system", "identifier_value", name="uq_patient_tenant_identifier"),
    )
    op.create_index("ix_patient_tenant_id", "patient", ["tenant_id"])
    op.create_index("ix_patient_tenant_identifier", "patient", ["tenant_id", "identifier_value"])
    op.create_index("ix_patient_tenant_name", "patient", ["tenant_id", "family_name", "given_name"])


def downgrade() -> None:
    op.drop_table("patient")
    op.drop_table("location")
    op.drop_table("practitioner")
    op.drop_table("organization")
    op.drop_table("tenant")
