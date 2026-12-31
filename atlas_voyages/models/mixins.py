"""Column mixins and helpers shared by the models."""

from __future__ import annotations

import datetime as dt
import enum

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

#: ``BIGINT`` primary key that still auto-increments on SQLite (used by the tests).
BIG_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def enum_type(enum_cls: type[enum.Enum]) -> sa.Enum:
    """Return a ``VARCHAR``-backed enum column type that stores the enum values."""
    return sa.Enum(
        enum_cls,
        native_enum=False,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


class IdMixin:
    """Surrogate ``BIGINT`` primary key."""

    id: Mapped[int] = mapped_column(BIG_ID, primary_key=True, autoincrement=True)


class TimestampMixin:
    """``created_at`` and ``updated_at``, both set by the database."""

    created_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()
    )
