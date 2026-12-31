"""Create and dispose a sandbox database, without touching other bind keys.

Several sandboxes (and the gateway itself) can run in one process, each on its own
bind key. Starting or stopping one only replaces or removes its own engine.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.pool import StaticPool

from atlas_voyages.models.core import db_session, engines, get_metadata

_IN_MEMORY_URLS = ("sqlite://", "sqlite:///:memory:")


def init_database(bind_key: str | None, database_url: str, *, create_tables: bool = True) -> None:
    """Create the engine for ``bind_key`` and the tables on its metadata.

    The model module of the sandbox must be imported first, so its tables exist.
    In-memory SQLite uses one shared connection, so every thread sees the same data.
    An engine already registered for the key is disposed and replaced.

    Args:
        bind_key (str | None): The sandbox's bind key, such as ``"adyenta"``.
        database_url (str): SQLAlchemy URL of the sandbox database.
        create_tables (bool): Create the tables on the metadata. The gateway turns this off for a
            real database, which is migrated instead.
    """
    options: dict[str, object] = {}

    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}

        if database_url in _IN_MEMORY_URLS:
            options["poolclass"] = StaticPool

    previous = engines.pop(bind_key, None)

    if previous is not None:
        previous.dispose()

    engines[bind_key] = sa.create_engine(database_url, **options)
    if create_tables:
        get_metadata(bind_key).create_all(engines[bind_key])


def dispose_database(bind_key: str) -> None:
    """Close the sessions and the engine of one sandbox. Other engines stay.

    Args:
        bind_key (str): The sandbox's bind key.
    """
    db_session.remove()
    engine = engines.pop(bind_key, None)

    if engine is not None:
        engine.dispose()
