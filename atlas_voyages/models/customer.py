"""Customers who book trips and pay for them."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model
from .mixins import IdMixin, TimestampMixin

if t.TYPE_CHECKING:
    from .booking import Booking
    from .payment import Payment
    from .payment_method import PaymentMethod


class Customer(IdMixin, TimestampMixin, Model):
    """A person who books and pays. Deleting one removes their saved cards only."""

    email: Mapped[str] = mapped_column(sa.String(254), unique=True)
    full_name: Mapped[str] = mapped_column(sa.String(120))

    payment_methods: Mapped[list[PaymentMethod]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", passive_deletes=True
    )
    bookings: Mapped[list[Booking]] = relationship(
        back_populates="customer", passive_deletes=True
    )
    payments: Mapped[list[Payment]] = relationship(
        back_populates="customer", passive_deletes=True
    )
