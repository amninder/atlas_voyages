"""The declarative ``Model`` base class, the engines and the thread-local session."""

from __future__ import annotations

import typing as t
from collections.abc import Mapping

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc
import sqlalchemy.orm as sa_orm
from sqlalchemy.pool import StaticPool

from .metadata import get_metadata
from .model import BindMixin, NameMixin, ReprMixin


class Model(BindMixin, NameMixin, ReprMixin, sa_orm.DeclarativeBase):
    """Parent of every model. Defines the default ``metadata``."""

    metadata = get_metadata(None)


# One engine per bind key. ``None`` is the default database.
engines: dict[str | None, sa.engine.Engine] = {}


IN_MEMORY_SQLITE_URL = "sqlite://"
"""URL of the default engine when ``configure_engines`` is called with no URLs."""

_IN_MEMORY_SQLITE_OPTIONS: dict[str, t.Any] = {
    "poolclass": StaticPool,
    "connect_args": {"check_same_thread": False},
}


def configure_engines(
    urls: Mapping[str | None, str] | None = None, **engine_options: t.Any
) -> None:
    """Create one engine per bind key and store them in ``engines``.

    Call this once at start-up, before the first query. Engines that were created
    earlier are disposed and replaced.

    Args:
        urls (Mapping[str | None, str] | None): Database URL for each bind key, such as ``{None:
            "...", "audit": "..."}``. When ``None`` (the default), a single default engine is made
            for an in-memory SQLite database that every thread and connection shares. An empty
            mapping creates no engines, which clears them.
        **engine_options (Any): Passed to ``sqlalchemy.create_engine`` for every engine. For the
            in-memory default they replace ``poolclass=StaticPool`` and
            ``connect_args={"check_same_thread": False}``.
    """
    if urls is None:
        urls = {None: IN_MEMORY_SQLITE_URL}
        engine_options = {**_IN_MEMORY_SQLITE_OPTIONS, **engine_options}

    for engine in engines.values():
        engine.dispose()

    engines.clear()

    for key, url in urls.items():
        engines[key] = sa.create_engine(url, **engine_options)


class Session(sa_orm.Session):
    """A ``Session`` that picks its engine from the bind key of the table queried.

    The bind key comes from ``table.metadata.info["bind_key"]``, which
    ``get_metadata`` sets. With no bind key, the default engine (``None``) is used.
    """

    def get_bind(
        self,
        mapper: t.Any | None = None,
        clause: t.Any | None = None,
        bind: sa.engine.Engine | sa.engine.Connection | None = None,
        **kwargs: t.Any,
    ) -> sa.engine.Engine | sa.engine.Connection:
        """Return the engine for the model or table being queried.

        Args:
            mapper (Any | None): A mapped class or mapper.
            clause (Any | None): A table or a statement that has one.
            bind (sqlalchemy.engine.Engine | sqlalchemy.engine.Connection | None): An engine or
                connection that was given explicitly. It wins.
            **kwargs (Any): Ignored. Accepted so the signature matches ``Session.get_bind``.

        Returns:
            sqlalchemy.engine.Engine | sqlalchemy.engine.Connection: The engine for the table's bind
                key.

        Raises:
            sqlalchemy.exc.UnboundExecutionError: The table's bind key has no engine.
        """
        if bind is not None:
            return bind

        if mapper is not None:
            try:
                mapper = sa.inspect(mapper)
            except sa_exc.NoInspectionAvailable as error:
                if isinstance(mapper, type):
                    raise sa_orm.exc.UnmappedClassError(mapper) from error

                raise

            # local_table, not persist_selectable, so joined inheritance finds the
            # child table's own metadata.
            engine = _clause_to_engine(mapper.local_table)

            if engine is not None:
                return engine

        if clause is not None:
            engine = _clause_to_engine(clause)

            if engine is not None:
                return engine

        if None in engines:
            return engines[None]

        return super().get_bind(mapper=mapper, clause=clause, bind=bind, **kwargs)


def _clause_to_engine(clause: sa.ClauseElement | None) -> sa.engine.Engine | None:
    """Return the engine for a table's bind key, or ``None`` if it has no bind key."""
    table = None

    if isinstance(clause, sa.Table):
        table = clause
    elif isinstance(clause, sa.UpdateBase) and isinstance(clause.table, sa.Table):
        table = clause.table

    if table is not None and "bind_key" in table.metadata.info:
        key = table.metadata.info["bind_key"]

        if key not in engines:
            raise sa_exc.UnboundExecutionError(
                f"Bind key {key!r} has no engine. Call configure_engines() first."
            )

        return engines[key]

    return None


# Thread-local: with no ``scopefunc``, ``scoped_session`` keeps one Session per thread
# in a ``threading.local``. Calling ``db_session()`` twice in one thread returns the
# same Session, and a second thread gets its own.
db_session: sa_orm.scoped_session[Session] = sa_orm.scoped_session(
    sa_orm.sessionmaker(class_=Session)
)
