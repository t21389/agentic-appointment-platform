"""Reusable SQLAlchemy mixins shared across domain models."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    """Adds a client-generated UUID primary key.

    The UUID is generated in Python (``uuid.uuid4``) rather than via a
    PostgreSQL server-side default (e.g. ``gen_random_uuid()``) so the same
    model code works unmodified against the SQLite engine used in tests and
    against PostgreSQL in every environment, without depending on the
    ``pgcrypto``/``uuid-ossp`` extensions being installed.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """Adds timezone-aware ``created_at`` / ``updated_at`` columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
