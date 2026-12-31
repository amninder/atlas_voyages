"""Behaviour shared by every model: naming, bind keys and ``__repr__``."""

from __future__ import annotations

import re
import typing as t

import sqlalchemy as sa
import sqlalchemy.orm as sa_orm

from .metadata import get_metadata


class ReprMixin:
    """Mixin that gives every model a readable ``__repr__``."""

    def __repr__(self) -> str:
        """Return ``<ClassName pk>``, or mark the object as transient or pending."""
        state = sa.inspect(self)
        assert state is not None

        if state.transient:
            pk = f"(transient {id(self)})"
        elif state.pending:
            pk = f"(pending {id(self)})"
        else:
            pk = ", ".join(map(str, state.identity))

        return f"<{type(self).__name__} {pk}>"


class BindMixin:
    """Set a model's ``metadata`` from its ``__bind_key__``.

    A model without ``__bind_key__`` keeps the metadata of its parent. A model that
    sets ``metadata`` or ``__table__`` itself is left alone. The metadata is only set
    on the child when it differs from the parent's.

    Attributes:
        metadata (sqlalchemy.MetaData): The ``MetaData`` the model's table is created on.
    """

    metadata: sa.MetaData

    @classmethod
    def __init_subclass__(cls: type[BindMixin], **kwargs: t.Any) -> None:
        """Give a model with a ``__bind_key__`` the ``MetaData`` of that bind key.

        Args:
            **kwargs (Any): Passed on to the parent class.
        """
        if not ("metadata" in cls.__dict__ or "__table__" in cls.__dict__) and hasattr(
            cls, "__bind_key__"
        ):
            metadata = get_metadata(getattr(cls, "__bind_key__", None))

            if metadata is not getattr(cls, "metadata", None):
                cls.metadata = metadata

        super().__init_subclass__(**kwargs)


class NameMixin:
    """Set ``__tablename__`` from the class name, and detect table inheritance.

    A name is set for non-abstract models that do not define ``__tablename__``. A
    model with no primary key gets no table of its own (single-table inheritance).

    Attributes:
        metadata (sqlalchemy.MetaData): The ``MetaData`` the model's table is created on.
    """

    metadata: sa.MetaData
    __tablename__: str
    __table__: sa.Table

    @classmethod
    def __init_subclass__(cls: type[NameMixin], **kwargs: t.Any) -> None:
        """Set ``__tablename__`` from the class name when the model needs one.

        Args:
            **kwargs (Any): Passed on to the parent class.
        """
        if should_set_tablename(cls):
            cls.__tablename__ = camel_to_snake_case(cls.__name__)

        super().__init_subclass__(**kwargs)

        # __table_cls__ has run. If it made no table, fall back to the parent table.
        if (
            "__tablename__" not in cls.__dict__
            and "__table__" in cls.__dict__
            and cls.__dict__["__table__"] is None
        ):
            del cls.__table__

    @classmethod
    def __table_cls__(cls, *args: t.Any, **kwargs: t.Any) -> sa.Table | None:
        """Choose the table a model uses. SQLAlchemy calls this during mapper setup.

        Returns ``None`` when the model has no primary key and a parent defines a
        table, which means single-table inheritance.

        Args:
            *args (Any): Passed on to ``sqlalchemy.Table``.
            **kwargs (Any): Passed on to ``sqlalchemy.Table``.

        Returns:
            sqlalchemy.Table | None: The table, or ``None`` for single-table inheritance, which
                reuses the parent's table.
        """
        schema = kwargs.get("schema")
        key = args[0] if schema is None else f"{schema}.{args[0]}"

        # A table with this name already exists, such as a reflected one: use it.
        if key in cls.metadata.tables:
            return sa.Table(*args, **kwargs)

        # A primary key means a real table, such as joined-table inheritance.
        for arg in args:
            if (isinstance(arg, sa.Column) and arg.primary_key) or isinstance(
                arg, sa.PrimaryKeyConstraint
            ):
                return sa.Table(*args, **kwargs)

        # No parent has a table: build one without a primary key, so SQLAlchemy
        # raises its normal "no primary key" error.
        for base in cls.__mro__[1:-1]:
            if "__table__" in base.__dict__:
                break
        else:
            return sa.Table(*args, **kwargs)

        # Single-table inheritance: use the parent table. __init_subclass__ then
        # deletes the empty __table__.
        if "__tablename__" in cls.__dict__:
            del cls.__tablename__

        return None


def should_set_tablename(cls: type) -> bool:
    """Decide whether ``__tablename__`` should be generated for a model.

    - Abstract models, and ``Model`` itself, never get one.
    - A ``declared_attr`` ``__tablename__`` is used as it is.
    - A name set on the class itself, or on an abstract class or mixin, is kept for
      the class itself and ignored for its subclasses, which get a generated name.
    - Otherwise a name is generated.

    ``__table_cls__`` later removes the name again when the model turns out to use
    single-table inheritance.

    Returns:
        bool: Whether the class needs a generated table name.
    """
    if (
        cls.__dict__.get("__abstract__", False)
        or not issubclass(cls, sa_orm.DeclarativeBase)
        or any(base is sa_orm.DeclarativeBase for base in cls.__bases__)
    ):
        return False

    for base in cls.__mro__:
        if "__tablename__" not in base.__dict__:
            continue

        if isinstance(base.__dict__["__tablename__"], sa_orm.declared_attr):
            return False

        return not (
            base is cls
            or base.__dict__.get("__abstract__", False)
            or not issubclass(base, sa_orm.DeclarativeBase)
        )

    return True


def camel_to_snake_case(name: str) -> str:
    """Convert a ``CamelCase`` name to ``snake_case``.

    Args:
        name (str): A class name such as ``HTTPServer``.

    Returns:
        str: The name in snake case, such as ``http_server``.

    Example:
        >>> from atlas_voyages.models.core.model import camel_to_snake_case
        >>> camel_to_snake_case("PaymentAttempt"), camel_to_snake_case("HTTPServer")
        ('payment_attempt', 'http_server')
    """
    name = re.sub(r"((?<=[a-z0-9])[A-Z]|(?!^)[A-Z](?=[a-z]))", r"_\1", name)
    return name.lower().lstrip("_")
