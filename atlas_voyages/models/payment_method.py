"""Saved cards and the per-PSP token aliases that stand in for them."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin, active_unique_index
from .mixins import BIG_ID, IdMixin, TimestampMixin

if t.TYPE_CHECKING:
    from .payment import Payment, PaymentAttempt
    from .psp import Psp


class PaymentMethod(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A card of Atlas's traveller. Holds display data only, never the card number or CVC.

    Attributes:
        brand (str): Card brand, such as ``visa``.
        last4 (str): Last four digits of the card.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        payments (list[Payment]): The payments made with this card.
        tokens (list[PaymentMethodToken]): The PSP tokens for the card.
    """

    __soft_delete_cascade__ = ("tokens",)

    brand: Mapped[str] = mapped_column(sa.String(32))
    last4: Mapped[str] = mapped_column(sa.String(4))
    exp_month: Mapped[int] = mapped_column(sa.SmallInteger)
    exp_year: Mapped[int] = mapped_column(sa.SmallInteger)

    payments: Mapped[list[Payment]] = relationship(
        back_populates="payment_method", passive_deletes=True
    )
    tokens: Mapped[list[PaymentMethodToken]] = relationship(
        back_populates="payment_method",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PaymentMethodToken(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """The alias one PSP issued for a card.

    A token only works at the PSP that issued it, so a card has at most one per PSP.

    Attributes:
        payment_method_id (int): Id of the saved card.
        psp_id (int): Id of the PSP.
        token (str): The PSP's token for the card.
        payment_method (PaymentMethod): The saved card.
        psp (Psp): The PSP.
        attempts (list[PaymentAttempt]): The tries at PSPs, in order.
    """

    __table_args__ = (
        active_unique_index(
            "uq_payment_method_token_method_psp_active", "payment_method_id", "psp_id"
        ),
        active_unique_index("uq_payment_method_token_psp_token_active", "psp_id", "token"),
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
