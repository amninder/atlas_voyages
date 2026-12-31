"""Soft delete: rows are marked with ``deleted_at`` and removed later by a nightly job.

Rules this module enforces on every model that uses :class:`SoftDeleteMixin`:

* The application never issues a ``DELETE``. ``session.delete(obj)`` and bulk
  ``delete(...)`` statements raise :class:`HardDeleteError`. Call :func:`soft_delete`.
* Normal ``SELECT`` statements, ``session.get`` and relationship loads skip rows that
  have ``deleted_at`` set. Pass ``execution_options(include_deleted=True)`` to see them.
* Only :func:`allow_hard_delete` lifts the guard. The nightly purge job uses it.

These checks protect code that goes through the SQLAlchemy session. They cannot stop
raw SQL on a connection, so in production also give the application's database role
no ``DELETE`` privilege on these tables and give it only to the purge job's role.
"""

from __future__ import annotations

import collections.abc as cabc
import contextlib
import contextvars
import datetime as dt
import typing as t

import sqlalchemy as sa
import sqlalchemy.orm as sa_orm
from sqlalchemy import event
from sqlalchemy.orm import Mapped, mapped_column

from .base import Model, Session

_allow_hard_delete: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "allow_hard_delete", default=False
)


class HardDeleteError(RuntimeError):
    """A ``DELETE`` was attempted on a soft-delete table outside the purge job."""


class SoftDeleteMixin:
    """Adds ``deleted_at`` (NULL while the row is alive) to a model.

    Attributes:
        deleted_at (datetime.datetime | None): When the application marked the row as deleted, or
            ``None``.
        __soft_delete_cascade__ (t.ClassVar[tuple[str, ...]]): Names of the relationships whose rows
            are owned by this one. :func:`soft_delete` marks them in the same call, the way ``ON
            DELETE CASCADE`` removes them when the purge job deletes the parent.
    """

    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        sa.DateTime(timezone=True), default=None, index=True
    )
    __soft_delete_cascade__: t.ClassVar[tuple[str, ...]] = ()


def active_unique_index(name: str, *columns: str) -> sa.Index:
    """Return a unique index that only covers rows that are not soft-deleted.

    A plain unique constraint would keep a deleted row's value (an e-mail address, a
    code) blocked until the purge job runs. This partial index frees it at once.

    Args:
        name (str): The index name.
        *columns (str): Column names the index is unique over.

    Returns:
        sqlalchemy.Index: A unique ``Index`` limited to ``deleted_at IS NULL`` on PostgreSQL and
            SQLite.

    Example:
        >>> from atlas_voyages.models.core import active_unique_index
        >>> index = active_unique_index("uq_demo_code_active", "code")
        >>> index.name, index.unique
        ('uq_demo_code_active', True)
    """
    where = sa.text("deleted_at IS NULL")
    return sa.Index(name, *columns, unique=True, postgresql_where=where, sqlite_where=where)


def soft_delete(obj: SoftDeleteMixin, *, now: dt.datetime | None = None) -> None:
    """Mark a row, and the rows it owns, as deleted. Nothing is sent to the database yet.

    A row that is already marked keeps its first timestamp. The change is written at
    the next flush or commit of the session that holds the object.

    Args:
        obj (SoftDeleteMixin): Any model that uses :class:`SoftDeleteMixin`.
        now (datetime.datetime | None): The deletion time. Defaults to the current UTC time.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.uow import unit_of_work
        >>> from atlas_voyages.models import Psp
        >>> from atlas_voyages.models.core import soft_delete
        >>> with unit_of_work() as session:
        ...     soft_delete(session.scalar(sa.select(Psp).where(Psp.code == "adyenta")))
        >>> with unit_of_work() as session:
        ...     [p.code for p in session.scalars(sa.select(Psp))]
        ['stripely']
    """
    _mark(obj, now or dt.datetime.now(dt.UTC))


def _mark(obj: SoftDeleteMixin, stamp: dt.datetime) -> None:
    """Set ``deleted_at`` on ``obj`` and recurse into the relationships it owns."""
    if obj.deleted_at is not None:
        return

    obj.deleted_at = stamp

    for name in obj.__soft_delete_cascade__:
        for child in getattr(obj, name):
            _mark(child, stamp)


@contextlib.contextmanager
def allow_hard_delete() -> cabc.Iterator[None]:
    """Allow real ``DELETE`` statements inside the block. Only the purge job uses this.

    Returns:
        Iterator[None]: Yields while hard deletes are allowed.

    Example:
        >>> import sqlalchemy as sa
        >>> from atlas_voyages.core.uow import unit_of_work
        >>> from atlas_voyages.models import Psp
        >>> from atlas_voyages.models.core import HardDeleteError, allow_hard_delete
        >>> with unit_of_work() as session:
        ...     session.delete(session.scalar(sa.select(Psp)))
        Traceback (most recent call last):
            ...
        atlas_voyages.models.core.soft_delete.HardDeleteError: ...
    """
    token = _allow_hard_delete.set(True)

    try:
        yield
    finally:
        _allow_hard_delete.reset(token)


def soft_delete_tables() -> list[sa.Table]:
    """Return the tables of every soft-delete model, parents before children.

    Returns:
        list[sqlalchemy.Table]: The tables in foreign-key order. Reverse the list to delete children
            first.

    Example:
        >>> from atlas_voyages.models.core import soft_delete_tables
        >>> "psp" in [table.name for table in soft_delete_tables()]
        True
        >>> "ledger_entry" in [table.name for table in soft_delete_tables()]
        False
    """
    sa_orm.configure_mappers()
    tables = {
        mapper.local_table
        for mapper in Model.registry.mappers
        if issubclass(mapper.class_, SoftDeleteMixin)
    }
    ordered: list[sa.Table] = []

    for metadata in {table.metadata for table in tables}:
        ordered.extend(table for table in metadata.sorted_tables if table in tables)

    return ordered


def _refuse(name: str) -> t.NoReturn:
    raise HardDeleteError(
        f"Hard delete of {name!r} is not allowed. Use soft_delete(); the nightly "
        "purge job removes rows that have deleted_at set."
    )


@event.listens_for(SoftDeleteMixin, "before_delete", propagate=True)
def _block_orm_deletes(
    mapper: sa_orm.Mapper[t.Any], connection: sa.Connection, target: SoftDeleteMixin
) -> None:
    """Refuse every ORM-issued ``DELETE`` of a soft-delete row.

    This runs for ``session.delete(obj)`` and also for orphans and cascades, which
    SQLAlchemy only finds in the middle of a flush.
    """
    if not _allow_hard_delete.get():
        _refuse(type(target).__tablename__)


@event.listens_for(Session, "do_orm_execute")
def _guard_and_filter(state: sa_orm.ORMExecuteState) -> None:
    """Block bulk deletes, and hide soft-deleted rows from ``SELECT`` statements."""
    if state.is_delete:
        table = getattr(state.statement, "table", None)

        if not _allow_hard_delete.get() and table in soft_delete_tables():
            _refuse(table.name)

        return

    if (
        state.is_select
        and not state.is_column_load
        and not state.is_relationship_load
        and not state.execution_options.get("include_deleted", False)
    ):
        state.statement = state.statement.options(
            sa_orm.with_loader_criteria(
                SoftDeleteMixin,
                lambda cls: cls.deleted_at.is_(None),
                include_aliases=True,
            )
        )
