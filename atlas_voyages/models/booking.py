"""Bookings and the items (flight, hotel stay, experience) inside them."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin
from .enums import BookingStatus, ProductType
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .customer import Customer
    from .payment import Payment
    from .supplier import Supplier


class Booking(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A customer's order. It outlives the customer: ``customer_id`` is set to NULL."""

    __soft_delete_cascade__ = ("items",)

    # Unique over all rows, deleted ones included: a reference is never reused.
    reference: Mapped[str] = mapped_column(sa.String(64), unique=True)
    customer_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("customer.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[BookingStatus] = mapped_column(
        enum_type(BookingStatus), server_default=BookingStatus.PENDING.value
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    total_amount_minor: Mapped[int] = mapped_column(sa.BigInteger)

    customer: Mapped[Customer | None] = relationship(back_populates="bookings")
    items: Mapped[list[BookingItem]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", passive_deletes=True
    )
    payments: Mapped[list[Payment]] = relationship(
        back_populates="booking", passive_deletes=True
    )


class BookingItem(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """One purchased product. ``supplier_id`` is set to NULL if the supplier is removed."""

    booking_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("booking.id", ondelete="CASCADE"), index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("supplier.id", ondelete="SET NULL"), index=True
    )
    product_type: Mapped[ProductType] = mapped_column(enum_type(ProductType))
    supplier_reference: Mapped[str | None] = mapped_column(sa.String(128))
    description: Mapped[str] = mapped_column(sa.String(255))
    status: Mapped[BookingStatus] = mapped_column(
        enum_type(BookingStatus), server_default=BookingStatus.PENDING.value
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)

    booking: Mapped[Booking] = relationship(back_populates="items")
    supplier: Mapped[Supplier | None] = relationship(back_populates="items")
