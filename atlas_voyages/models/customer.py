"""Customers who book trips and pay for them."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin, active_unique_index
from .mixins import IdMixin, TimestampMixin

if t.TYPE_CHECKING:
    from .booking import Booking
    from .payment import Payment
    from .payment_method import PaymentMethod


class Customer(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A person who books and pays. Deleting one also deletes their saved cards, but keeps bookings and payments."""

    __soft_delete_cascade__ = ("payment_methods",)
    __table_args__ = (active_unique_index("uq_customer_email_active", "email"),)

    email: Mapped[str] = mapped_column(sa.String(254))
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
