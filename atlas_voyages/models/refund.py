"""Refunds of a successful charge."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin
from .enums import RefundStatus
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .payment import PaymentAttempt


class Refund(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A full or partial refund against the attempt that charged the card.

    ``amount_minor`` is always explicit, because Adyenta cannot infer a full refund.
    """

    payment_attempt_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("payment_attempt.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[RefundStatus] = mapped_column(
        enum_type(RefundStatus), server_default=RefundStatus.PENDING.value
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    psp_refund_id: Mapped[str | None] = mapped_column(sa.String(128))
    reason: Mapped[str | None] = mapped_column(sa.String(255))

    attempt: Mapped[PaymentAttempt] = relationship(back_populates="refunds")
