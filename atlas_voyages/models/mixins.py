"""Column mixins and helpers shared by the models."""

from __future__ import annotations

import datetime as dt
import enum

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

#: ``BIGINT`` primary key that still auto-increments on SQLite (used by the tests).
BIG_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def enum_type(enum_cls: type[enum.Enum]) -> sa.Enum:
    """Return a ``VARCHAR``-backed enum column type that stores the enum values.

    Args:
        enum_cls (type[enum.Enum]): The enum to store.

    Returns:
        sqlalchemy.Enum: A column type that stores the enum's values as text.

    Example:
        >>> from atlas_voyages.models.enums import Region
        >>> from atlas_voyages.models.mixins import enum_type
        >>> enum_type(Region).enums
        ['us', 'eu', 'east_asia']
    """
    return sa.Enum(
        enum_cls,
        native_enum=False,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


class IdMixin:
    """Surrogate ``BIGINT`` primary key.

    Attributes:
        id (int): Primary key.
    """

    id: Mapped[int] = mapped_column(BIG_ID, primary_key=True, autoincrement=True)


class TimestampMixin:
    """``created_at`` and ``updated_at``, both set by the database.

    Attributes:
        created_at (datetime.datetime): When the row was created.
        updated_at (datetime.datetime): When the row was last changed. Set by the database.
    """

    created_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()
    )
