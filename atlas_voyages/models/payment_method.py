"""Saved cards and the per-PSP token aliases that stand in for them."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model
from .mixins import BIG_ID, IdMixin, TimestampMixin

if t.TYPE_CHECKING:
    from .customer import Customer
    from .payment import PaymentAttempt
    from .psp import Psp


class PaymentMethod(IdMixin, TimestampMixin, Model):
    """A customer's card. Holds display data only, never the card number or CVC."""

    customer_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("customer.id", ondelete="CASCADE"), index=True
    )
    brand: Mapped[str] = mapped_column(sa.String(32))
    last4: Mapped[str] = mapped_column(sa.String(4))
    exp_month: Mapped[int] = mapped_column(sa.SmallInteger)
    exp_year: Mapped[int] = mapped_column(sa.SmallInteger)

    customer: Mapped[Customer] = relationship(back_populates="payment_methods")
    tokens: Mapped[list[PaymentMethodToken]] = relationship(
        back_populates="payment_method",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PaymentMethodToken(IdMixin, TimestampMixin, Model):
    """The alias one PSP issued for a card.

    A token only works at the PSP that issued it, so a card has at most one per PSP.
    """

    __table_args__ = (
        sa.UniqueConstraint("payment_method_id", "psp_id"),
        sa.UniqueConstraint("psp_id", "token"),
    )

    payment_method_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("payment_method.id", ondelete="CASCADE")
    )
    psp_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="CASCADE")
    )
    token: Mapped[str] = mapped_column(sa.String(255))

    payment_method: Mapped[PaymentMethod] = relationship(back_populates="tokens")
    psp: Mapped[Psp] = relationship(back_populates="tokens")
    attempts: Mapped[list[PaymentAttempt]] = relationship(
        back_populates="token", passive_deletes=True
    )
