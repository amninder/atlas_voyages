"""Create and dispose a sandbox database."""

from __future__ import annotations

from sqlalchemy.pool import StaticPool

from atlas_voyages.models.core import (
    configure_engines,
    db_session,
    engines,
    get_metadata,
)

_IN_MEMORY_URLS = ("sqlite://", "sqlite:///:memory:")


def init_database(bind_key: str, database_url: str) -> None:
    """Create the engine for ``bind_key`` and the tables on its metadata.

    The model module of the sandbox must be imported first, so its tables exist.
    In-memory SQLite uses one shared connection, so every thread sees the same data.

    Args:
        bind_key: The sandbox's bind key, such as ``"adyenta"``.
        database_url: SQLAlchemy URL of the sandbox database.
    """
    options: dict[str, object] = {}

    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}

        if database_url in _IN_MEMORY_URLS:
            options["poolclass"] = StaticPool

    configure_engines({bind_key: database_url}, **options)
    get_metadata(bind_key).create_all(engines[bind_key])


def dispose_database() -> None:
    """Close the sessions and connections of the sandbox database."""
    db_session.remove()
    configure_engines({})
