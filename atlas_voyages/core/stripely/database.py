"""Create and dispose the Stripely sandbox database."""

from __future__ import annotations

from atlas_voyages.constants.stripely import STRIPELY_BIND_KEY
from atlas_voyages.core.sandbox import database
from atlas_voyages.models import stripely as _models  # noqa: F401  (registers the tables)

from .settings import Settings


def init_database(settings: Settings) -> None:
    """Create the engine for the ``stripely`` bind key and its tables.

    Args:
        settings (Settings): Provides ``database_url``.
    """
    database.init_database(STRIPELY_BIND_KEY, settings.database_url)


def dispose_database() -> None:
    """Close the sessions and connections of the sandbox database."""
    database.dispose_database(STRIPELY_BIND_KEY)
