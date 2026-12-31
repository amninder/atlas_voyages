"""Data of the Stripely sandbox processor, kept in its own ``stripely`` database.

These tables belong to the simulated vendor, not to the gateway. They live on their
own ``MetaData`` through ``__bind_key__``, so they never mix with the gateway tables.
"""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atlas_voyages.constants.stripely import STRIPELY_BIND_KEY, CardBehavior

from .core import Model
from .mixins import enum_type


class StripelyToken(Model):
    """A tokenized card. The card number is stored encrypted, the CVC never is.

    ``behavior`` is decided from the card number when the token is created, so a
    charge never has to decrypt the number.
    """

    __bind_key__ = STRIPELY_BIND_KEY

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    brand: Mapped[str] = mapped_column(sa.String(32))
    last4: Mapped[str] = mapped_column(sa.String(4))
    exp_month: Mapped[int] = mapped_column(sa.SmallInteger)
    exp_year: Mapped[int] = mapped_column(sa.SmallInteger)
    fingerprint: Mapped[str] = mapped_column(sa.String(64), index=True)
    behavior: Mapped[CardBehavior] = mapped_column(enum_type(CardBehavior))
    pan_ciphertext: Mapped[bytes] = mapped_column(sa.LargeBinary)
    pan_nonce: Mapped[bytes] = mapped_column(sa.LargeBinary)
    created: Mapped[int] = mapped_column(sa.BigInteger)

    charges: Mapped[list[StripelyCharge]] = relationship(
        back_populates="token", passive_deletes=True
    )


class StripelyCharge(Model):
    """A successful charge. A token that was charged cannot be deleted (RESTRICT)."""

    __bind_key__ = STRIPELY_BIND_KEY

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    source: Mapped[str] = mapped_column(
        sa.String(64), sa.ForeignKey("stripely_token.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[int] = mapped_column(sa.BigInteger)
    currency: Mapped[str] = mapped_column(sa.String(3))
    reference: Mapped[str] = mapped_column(sa.String(255))
    status: Mapped[str] = mapped_column(sa.String(16))
    created: Mapped[int] = mapped_column(sa.BigInteger)

    token: Mapped[StripelyToken] = relationship(back_populates="charges")
    refunds: Mapped[list[StripelyRefund]] = relationship(
        back_populates="charge", cascade="all, delete-orphan", passive_deletes=True
    )


class StripelyRefund(Model):
    """A refund of a charge. It is owned by the charge and goes with it (CASCADE)."""

    __bind_key__ = STRIPELY_BIND_KEY

    id: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    charge_id: Mapped[str] = mapped_column(
        sa.String(64), sa.ForeignKey("stripely_charge.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[int] = mapped_column(sa.BigInteger)
    status: Mapped[str] = mapped_column(sa.String(16))
    created: Mapped[int] = mapped_column(sa.BigInteger)

    charge: Mapped[StripelyCharge] = relationship(back_populates="refunds")


class StripelyIdempotencyKey(Model):
    """The stored answer for an ``Idempotency-Key``, replayed for 24 hours.

    ``charge_id`` is set to NULL if the charge is deleted, so the answer survives.
    """

    __bind_key__ = STRIPELY_BIND_KEY

    key: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    status_code: Mapped[int] = mapped_column(sa.SmallInteger)
    response: Mapped[dict[str, t.Any]] = mapped_column(sa.JSON)
    charge_id: Mapped[str | None] = mapped_column(
        sa.String(64), sa.ForeignKey("stripely_charge.id", ondelete="SET NULL"), index=True
    )
    created: Mapped[int] = mapped_column(sa.BigInteger)
