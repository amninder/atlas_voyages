"""Alembic environment: migrates the gateway database (the default bind).

The Stripely and Adyenta sandboxes are throw-away mocks on their own bind keys and
create their tables at start-up. Only the gateway's schema is migrated.

The URL comes from, in order: a connection passed in ``config.attributes["connection"]``
(tests), ``sqlalchemy.url`` in the config, or ``GATEWAY_DATABASE_URL``.
"""

from __future__ import annotations

import logging.config
import os

import sqlalchemy as sa
from alembic import context

from atlas_voyages import models as _models  # noqa: F401  (registers the tables)
from atlas_voyages.models.core import get_metadata

config = context.config

if config.config_file_name is not None and config.attributes.get(
    "configure_logger", True
):
    logging.config.fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = get_metadata(None)
OPTIONS = {"target_metadata": target_metadata, "compare_type": True}


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url") or os.environ.get(
        "GATEWAY_DATABASE_URL"
    )

    if not url:
        raise SystemExit("Set GATEWAY_DATABASE_URL to the database to migrate.")

    return url


def run_migrations_offline() -> None:
    """Write the SQL instead of running it (``alembic upgrade head --sql``)."""
    context.configure(
        url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"}, **OPTIONS
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations against the database."""
    connection = config.attributes.get("connection")

    if connection is not None:
        context.configure(connection=connection, **OPTIONS)

        with context.begin_transaction():
            context.run_migrations()

        return

    engine = sa.create_engine(_url(), poolclass=sa.pool.NullPool)

    with engine.connect() as connection:
        context.configure(connection=connection, **OPTIONS)

        with context.begin_transaction():
            context.run_migrations()

    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
