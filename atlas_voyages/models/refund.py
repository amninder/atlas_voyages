"""Refunds of a successful charge."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin
from .enums import RefundStatus
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .ledger import LedgerEntry
    from .payment import PaymentAttempt


class Refund(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A full or partial refund against the attempt that charged the card.

    ``amount_minor`` is always explicit, because Adyenta cannot infer a full refund.
    ``idempotency_key`` is the caller's key. It is unique over all rows, deleted ones
    included, so a retried request finds the refund it already made.

    Attributes:
        payment_attempt_id (int): Id of the attempt that caused the entry.
        idempotency_key (str): The caller's key. A repeat returns the first answer.
        status (RefundStatus): ``pending``, ``succeeded``, ``failed`` or ``unknown``.
        currency (str): ISO 4217 currency code.
        amount_minor (int): Amount in minor units, such as cents.
        psp_refund_id (str | None): The vendor's id for the refund.
        reason (str | None): Why the refund was made, if given.
        error_message (str | None): Free text about what went wrong.
        attempt (PaymentAttempt): The attempt that was charged and is being refunded.
        ledger_entries (list[LedgerEntry]): The money movements posted for this row.
    """

    __table_args__ = (sa.UniqueConstraint("idempotency_key"),)

    payment_attempt_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("payment_attempt.id", ondelete="CASCADE"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(sa.String(64))
    status: Mapped[RefundStatus] = mapped_column(
        enum_type(RefundStatus), server_default=RefundStatus.PENDING.value
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    psp_refund_id: Mapped[str | None] = mapped_column(sa.String(128))
    reason: Mapped[str | None] = mapped_column(sa.String(255))
    error_message: Mapped[str | None] = mapped_column(sa.Text)

    attempt: Mapped[PaymentAttempt] = relationship(back_populates="refunds")
    ledger_entries: Mapped[list[LedgerEntry]] = relationship(
        back_populates="refund", passive_deletes=True
    )
