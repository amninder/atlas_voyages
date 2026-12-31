"""Create and dispose the gateway database (the default bind)."""

from __future__ import annotations

from atlas_voyages import models as _models  # noqa: F401  (registers the tables)
from atlas_voyages.core.sandbox import database

from .settings import Settings


def init_database(settings: Settings) -> None:
    """Create the engine for the default bind and the gateway tables.

    ``create_all`` is for development and tests. A real deployment runs migrations.

    Args:
        settings: Provides ``database_url``.
    """
    database.init_database(None, settings.database_url)


def dispose_database() -> None:
    """Close the sessions and connections of the gateway database."""
    database.dispose_database(None)
