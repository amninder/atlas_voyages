"""Data of the Adyenta sandbox processor, kept in its own ``adyenta`` database.

These tables belong to the simulated vendor, not to the gateway. They live on their
own ``MetaData`` through ``__bind_key__``, so they never mix with the gateway tables.
Adyenta has no idempotency, so there is no idempotency table.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atlas_voyages.constants.adyenta import ADYENTA_BIND_KEY
from atlas_voyages.constants.sandbox import CardBehavior

from .core import Model
from .mixins import enum_type


class AdyentaToken(Model):
    """A tokenized card (``ADYC-...``). The card number is stored encrypted, the CVC never is.

    ``behavior`` is decided from the card number when the token is created, so a
    charge never has to decrypt the number.

    Attributes:
        id (str): The token alias.
        brand (str): Card brand, such as ``visa``.
        last4 (str): Last four digits of the card.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        fingerprint (str): A hash that identifies the card number without revealing it.
        behavior (CardBehavior): What the sandbox does for this card.
        pan_ciphertext (bytes): The card number, encrypted with AES-256-GCM.
        pan_nonce (bytes): The nonce used to encrypt the card number.
        created (int): Creation time as a Unix timestamp.
        transactions (list[AdyentaTransaction]): The transactions made with this token.
    """

    __bind_key__ = ADYENTA_BIND_KEY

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

    transactions: Mapped[list[AdyentaTransaction]] = relationship(
        back_populates="token", passive_deletes=True
    )


class AdyentaTransaction(Model):
    """A charge (authorised or refused) or a refund, found by its ``pspReference``.

    A token that was charged cannot be deleted (RESTRICT). A refund belongs to its
    charge and goes with it (CASCADE). Amounts are minor units (cents).

    Attributes:
        psp_reference (str): The vendor's reference for the transaction.
        kind (str): The kind of record.
        result_code (str): The vendor's result code.
        merchant_account (str): The merchant account the transaction belongs to.
        merchant_reference (str | None): Atlas's own reference, such as a booking id.
        amount_minor (int): Amount in minor units, such as cents.
        currency (str): ISO 4217 currency code.
        card_token (str | None): The token alias that stands for the card.
        original_psp_reference (str | None): The reference of the charge that is refunded.
        refusal_code (str | None): The vendor's refusal code.
        refusal_reason (str | None): The vendor's refusal text.
        created (int): Creation time as a Unix timestamp.
        token (AdyentaToken | None): The PSP's token for the card.
        original (AdyentaTransaction | None): The transaction a refund belongs to.
        refunds (list[AdyentaTransaction]): The refunds.
    """

    __bind_key__ = ADYENTA_BIND_KEY

    psp_reference: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(sa.String(16))
    result_code: Mapped[str] = mapped_column(sa.String(16))
    merchant_account: Mapped[str] = mapped_column(sa.String(64))
    merchant_reference: Mapped[str | None] = mapped_column(sa.String(128))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    currency: Mapped[str] = mapped_column(sa.String(3))
    card_token: Mapped[str | None] = mapped_column(
        sa.String(64), sa.ForeignKey("adyenta_token.id", ondelete="RESTRICT"), index=True
    )
    original_psp_reference: Mapped[str | None] = mapped_column(
        sa.String(32),
        sa.ForeignKey("adyenta_transaction.psp_reference", ondelete="CASCADE"),
        index=True,
    )
    refusal_code: Mapped[str | None] = mapped_column(sa.String(8))
    refusal_reason: Mapped[str | None] = mapped_column(sa.String(64))
    created: Mapped[int] = mapped_column(sa.BigInteger)

    token: Mapped[AdyentaToken | None] = relationship(back_populates="transactions")
    original: Mapped[AdyentaTransaction | None] = relationship(
        back_populates="refunds", remote_side="AdyentaTransaction.psp_reference"
    )
    refunds: Mapped[list[AdyentaTransaction]] = relationship(
        back_populates="original", cascade="all, delete-orphan", passive_deletes=True
    )
