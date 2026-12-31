"""Payments and the PSP attempts made to collect them."""

from __future__ import annotations

import datetime as dt
import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin
from .enums import AttemptOutcome, PaymentStatus
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .booking import Booking
    from .customer import Customer
    from .payment_method import PaymentMethodToken
    from .psp import Psp
    from .refund import Refund


class Payment(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A request to collect money.

    It is kept for the books when its booking, customer or requested PSP is deleted:
    those references are set to NULL.
    """

    __soft_delete_cascade__ = ("attempts",)

    booking_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("booking.id", ondelete="SET NULL"), index=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("customer.id", ondelete="SET NULL"), index=True
    )
    requested_psp_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus), server_default=PaymentStatus.PENDING.value
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)

    booking: Mapped[Booking | None] = relationship(back_populates="payments")
    customer: Mapped[Customer | None] = relationship(back_populates="payments")
    requested_psp: Mapped[Psp | None] = relationship(back_populates="requested_payments")
    attempts: Mapped[list[PaymentAttempt]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PaymentAttempt.sequence",
    )


class PaymentAttempt(IdMixin, SoftDeleteMixin, Model):
    """One charge sent to one PSP, including fallback attempts.

    ``outcome`` is NULL while the call is in flight. ``psp_transaction_id`` is the
    Stripely charge id or the Adyenta ``pspReference``. The idempotency key is stored
    before the call so a retry reuses it.
    """

    __soft_delete_cascade__ = ("refunds",)
    # Unique over all rows, deleted ones included, so a key is never reused.
    __table_args__ = (
        sa.UniqueConstraint("payment_id", "sequence"),
        sa.UniqueConstraint("psp_id", "idempotency_key"),
    )

    payment_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("payment.id", ondelete="CASCADE")
    )
    psp_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="SET NULL")
    )
    payment_method_token_id: Mapped[int | None] = mapped_column(
        BIG_ID,
        sa.ForeignKey("payment_method_token.id", ondelete="SET NULL"),
        index=True,
    )
    sequence: Mapped[int] = mapped_column(sa.Integer)
    idempotency_key: Mapped[str] = mapped_column(sa.String(64))
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    outcome: Mapped[AttemptOutcome | None] = mapped_column(enum_type(AttemptOutcome))
    psp_transaction_id: Mapped[str | None] = mapped_column(sa.String(128))
    decline_code: Mapped[str | None] = mapped_column(sa.String(64))
    error_message: Mapped[str | None] = mapped_column(sa.Text)
    started_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    completed_at: Mapped[dt.datetime | None] = mapped_column(sa.DateTime(timezone=True))

    payment: Mapped[Payment] = relationship(back_populates="attempts")
    psp: Mapped[Psp | None] = relationship(back_populates="attempts")
    token: Mapped[PaymentMethodToken | None] = relationship(back_populates="attempts")
    refunds: Mapped[list[Refund]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", passive_deletes=True
    )
