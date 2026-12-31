"""Run Alembic migrations from code, and check a database is up to date.

``make migrate`` is the normal way to migrate. These helpers let the gateway refuse to
start on an out-of-date schema, and let tests run the migrations on any engine.
"""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

SCRIPT_LOCATION = Path(__file__).resolve().parents[2] / "migrations"


class SchemaOutOfDate(RuntimeError):
    """The database is not at the latest migration."""


def alembic_config(connection: sa.Connection | None = None) -> Config:
    """Return the Alembic config, optionally bound to an open connection.

    Args:
        connection (sqlalchemy.Connection | None): Run migrations on this connection instead of
            opening one.

    Returns:
        Config: A config that points at the packaged migrations.
    """
    config = Config()
    config.set_main_option("script_location", str(SCRIPT_LOCATION))
    config.attributes["configure_logger"] = False

    if connection is not None:
        config.attributes["connection"] = connection

    return config


def head_revision() -> str:
    """Return the id of the latest migration.

    Returns:
        str: The latest revision's id.

    Example:
        >>> from atlas_voyages.core.gateway import migrations
        >>> migrations.head_revision()
        '0001'
    """
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    assert head is not None  # there is always an initial migration
    return head


def current_revision(engine: sa.Engine) -> str | None:
    """Return the migration the database is at, or ``None`` if it was never migrated.

    Args:
        engine (sqlalchemy.Engine): The database to look at.

    Returns:
        str | None: The revision id, or ``None`` if never migrated.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.gateway import migrations
        >>> engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
        >>> migrations.current_revision(engine) is None
        True
        >>> migrations.upgrade(engine)
        >>> migrations.current_revision(engine)
        '0001'
    """
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def upgrade(engine: sa.Engine, revision: str = "head") -> None:
    """Migrate the database up to ``revision``.

    Args:
        engine (sqlalchemy.Engine): The database to migrate.
        revision (str): The revision to go up to. ``"head"`` is the latest.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.gateway import migrations
        >>> engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
        >>> migrations.upgrade(engine)
        >>> sorted(sa.inspect(engine).get_table_names())[:3]
        ['alembic_version', 'ledger_entry', 'payment']
    """
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), revision)


def downgrade(engine: sa.Engine, revision: str) -> None:
    """Migrate the database down to ``revision`` (``"base"`` removes everything).

    Args:
        engine (sqlalchemy.Engine): The database to migrate.
        revision (str): The revision to go down to, or ``"base"`` for none.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.gateway import migrations
        >>> engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
        >>> migrations.upgrade(engine)
        >>> migrations.downgrade(engine, "base")
        >>> sa.inspect(engine).get_table_names()
        ['alembic_version']
    """
    with engine.begin() as connection:
        command.downgrade(alembic_config(connection), revision)


def require_current(engine: sa.Engine) -> None:
    """Raise unless the database is at the latest migration.

    Args:
        engine (sqlalchemy.Engine): The database to check.

    Raises:
        SchemaOutOfDate: The database was never migrated, or is behind (or ahead of) this code.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.gateway import migrations
        >>> engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
        >>> migrations.require_current(engine)
        Traceback (most recent call last):
            ...
        atlas_voyages.core.gateway.migrations.SchemaOutOfDate: ...
        >>> migrations.upgrade(engine)
        >>> migrations.require_current(engine)
    """
    current, head = current_revision(engine), head_revision()

    if current != head:
        raise SchemaOutOfDate(
            f"The database is at migration {current or 'none'}, the code needs {head}. "
            "Run 'make migrate' first."
        )
