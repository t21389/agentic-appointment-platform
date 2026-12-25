"""Central import point that registers all ORM models on ``Base.metadata``.

Alembic's ``env.py`` imports this module (indirectly, via
``app.core.database``) so that every mapped class is registered on
``Base.metadata`` before autogenerate compares it against the database.
Without this import, modules that are never otherwise imported by the
running application would be invisible to autogenerate.
"""

from app.modules.configuration.models import (  # noqa: F401
    EHRIntegration,
    ExternalResourceMapping,
    Tenant,
)
from app.modules.directory.models import (  # noqa: F401
    AppointmentType,
    Clinic,
    ClinicProvider,
    Location,
    Provider,
    ProviderAppointmentType,
    ProviderLocation,
)

__all__ = [
    "Tenant",
    "EHRIntegration",
    "ExternalResourceMapping",
    "Clinic",
    "Provider",
    "Location",
    "AppointmentType",
    "ClinicProvider",
    "ProviderLocation",
    "ProviderAppointmentType",
]
