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

    Attributes:
        id (str): The token id, starting with ``tok_``.
        brand (str): Card brand, such as ``visa``.
        last4 (str): Last four digits of the card.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        fingerprint (str): A hash that identifies the card number without revealing it.
        behavior (CardBehavior): What the sandbox does for this card.
        pan_ciphertext (bytes): The card number, encrypted with AES-256-GCM.
        pan_nonce (bytes): The nonce used to encrypt the card number.
        created (int): Creation time as a Unix timestamp.
        charges (list[StripelyCharge]): The charges made with this token.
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
    """A successful charge. A token that was charged cannot be deleted (RESTRICT).

    Attributes:
        id (str): The charge id, starting with ``ch_``.
        source (str): The card the charge was made with.
        amount (int): Amount in minor units.
        currency (str): ISO 4217 currency code.
        reference (str): A reference.
        status (str): ``succeeded`` or ``failed``.
        created (int): Creation time as a Unix timestamp.
        token (StripelyToken): The PSP's token for the card.
        refunds (list[StripelyRefund]): The refunds.
    """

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
    """A refund of a charge. It is owned by the charge and goes with it (CASCADE).

    Attributes:
        id (str): The refund id, starting with ``re_``.
        charge_id (str): Id of the charge.
        amount (int): Amount in minor units.
        status (str): ``succeeded`` or ``failed``.
        created (int): Creation time as a Unix timestamp.
        charge (StripelyCharge): The charge the refund belongs to.
    """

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

    Attributes:
        key (str): The idempotency key.
        status_code (int): HTTP status code.
        response (dict[str, Any]): The vendor's answer.
        charge_id (str | None): Id of the charge.
        created (int): Creation time as a Unix timestamp.
    """

    __bind_key__ = STRIPELY_BIND_KEY

    key: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    status_code: Mapped[int] = mapped_column(sa.SmallInteger)
    response: Mapped[dict[str, t.Any]] = mapped_column(sa.JSON)
    charge_id: Mapped[str | None] = mapped_column(
        sa.String(64), sa.ForeignKey("stripely_charge.id", ondelete="SET NULL"), index=True
    )
    created: Mapped[int] = mapped_column(sa.BigInteger)
