"""Create and dispose the sandbox database."""

from __future__ import annotations

from sqlalchemy.pool import StaticPool

from atlas_voyages.constants.stripely import STRIPELY_BIND_KEY
from atlas_voyages.models import stripely as _models  # noqa: F401 (registers the tables)
from atlas_voyages.models.core import (
    configure_engines,
    db_session,
    engines,
    get_metadata,
)

from .settings import Settings

_IN_MEMORY_URLS = ("sqlite://", "sqlite:///:memory:")


def init_database(settings: Settings) -> None:
    """Create the engine for the ``stripely`` bind key and its tables.

    In-memory SQLite uses one shared connection, so every thread sees the same data.

    Args:
        settings: Provides ``database_url``.
    """
    options: dict[str, object] = {}

    if settings.database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}

        if settings.database_url in _IN_MEMORY_URLS:
            options["poolclass"] = StaticPool

    configure_engines({STRIPELY_BIND_KEY: settings.database_url}, **options)
    get_metadata(STRIPELY_BIND_KEY).create_all(engines[STRIPELY_BIND_KEY])


def dispose_database() -> None:
    """Close the sessions and connections of the sandbox database."""
    db_session.remove()
    configure_engines({})
