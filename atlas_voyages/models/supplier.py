"""Travel suppliers (airlines, hotels, tour operators) behind the platform."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin, active_unique_index
from .enums import ProductType
from .mixins import IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .booking import BookingItem


class Supplier(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A vendor for one product type.

    A lower ``priority`` is tried first. If a supplier is unavailable the next
    enabled supplier of the same ``product_type`` is used.
    """

    __table_args__ = (active_unique_index("uq_supplier_code_active", "code"),)

    code: Mapped[str] = mapped_column(sa.String(32))
    name: Mapped[str] = mapped_column(sa.String(120))
    product_type: Mapped[ProductType] = mapped_column(enum_type(ProductType), index=True)
    is_enabled: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.true())
    priority: Mapped[int] = mapped_column(sa.Integer, server_default="100")

    items: Mapped[list[BookingItem]] = relationship(
        back_populates="supplier", passive_deletes=True
    )
