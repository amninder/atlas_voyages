"""Create and dispose the gateway database (the default bind)."""

from __future__ import annotations

from atlas_voyages import models as _models  # noqa: F401  (registers the tables)
from atlas_voyages.core.sandbox import database
from atlas_voyages.models.core import engines

from . import migrations
from .settings import Settings

_IN_MEMORY = ("sqlite://", "sqlite:///:memory:")


def init_database(settings: Settings) -> None:
    """Create the engine for the default bind and make sure the schema exists.

    An in-memory SQLite database lives only as long as the process, so its tables are
    created directly. Any other database must already be migrated (``make migrate``),
    and the gateway refuses to start on one that is not.

    Args:
        settings (Settings): Provides ``database_url``.

    Raises:
        SchemaOutOfDate: A real database is not at the latest migration.
    """
    in_memory = settings.database_url in _IN_MEMORY
    database.init_database(None, settings.database_url, create_tables=in_memory)

    if not in_memory:
        try:
            migrations.require_current(engines[None])
        except migrations.SchemaOutOfDate:
            database.dispose_database(None)
            raise


def dispose_database() -> None:
    """Close the sessions and connections of the gateway database."""
    database.dispose_database(None)
