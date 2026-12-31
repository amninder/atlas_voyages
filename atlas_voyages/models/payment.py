"""Payments and the PSP attempts made to collect them."""

from __future__ import annotations

import datetime as dt
import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin
from .enums import AttemptOutcome, PaymentStatus, Region
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .ledger import LedgerEntry
    from .payment_method import PaymentMethod, PaymentMethodToken
    from .psp import Psp
    from .refund import Refund


class Payment(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A request from Atlas to collect money.

    ``idempotency_key`` is the caller's key. It is unique over all rows, deleted ones
    included, so a retried request finds the payment it already made instead of
    charging twice. ``merchant_reference`` is Atlas's own reference (for example a
    booking number). It is opaque to us and is not a foreign key.

    ``deadline_at`` is when the fare expires. Failover to another PSP happens only
    before it. ``requested_psp_id`` is the PSP the caller asked for, if any, and
    ``allow_fallback`` says whether another PSP may be used when it is unavailable.

    The payment is kept for the books when its card or requested PSP is deleted: those
    references are set to NULL.

    Attributes:
        idempotency_key (str): The caller's key. A repeat returns the first answer.
        merchant_reference (str): Atlas's own reference, such as a booking id.
        region (Region): Traffic region: ``us``, ``eu`` or ``east_asia``.
        payment_method_id (int | None): Id of the saved card.
        requested_psp_id (int | None): Id of the PSP the caller asked for, if any.
        allow_fallback (bool): Whether other PSPs may take over from the named one.
        status (PaymentStatus): ``pending``, ``succeeded``, ``failed``, ``expired``,
            ``needs_reconciliation``, ``partially_refunded`` or ``refunded``.
        currency (str): ISO 4217 currency code.
        amount_minor (int): Amount in minor units, such as cents.
        deadline_at (datetime.datetime): When failover stops.
        payment_method (PaymentMethod | None): The saved card.
        requested_psp (Psp | None): The PSP the caller asked for, if any.
        attempts (list[PaymentAttempt]): The attempts at PSPs, in order.
        ledger_entries (list[LedgerEntry]): The ledger rows posted for the payment.
    """

    __soft_delete_cascade__ = ("attempts",)
    __table_args__ = (
        sa.UniqueConstraint("idempotency_key"),
        sa.CheckConstraint("amount_minor > 0", name="amount_positive"),
    )

    idempotency_key: Mapped[str] = mapped_column(sa.String(64))
    merchant_reference: Mapped[str] = mapped_column(sa.String(128), index=True)
    region: Mapped[Region] = mapped_column(enum_type(Region), index=True)
    payment_method_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("payment_method.id", ondelete="SET NULL"), index=True
    )
    requested_psp_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="SET NULL"), index=True
    )
    allow_fallback: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())
    status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus), server_default=PaymentStatus.PENDING.value, index=True
    )
    currency: Mapped[str] = mapped_column(sa.String(3))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    deadline_at: Mapped[dt.datetime] = mapped_column(sa.DateTime(timezone=True))

    payment_method: Mapped[PaymentMethod | None] = relationship(back_populates="payments")
    requested_psp: Mapped[Psp | None] = relationship(back_populates="requested_payments")
    attempts: Mapped[list[PaymentAttempt]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PaymentAttempt.sequence",
    )
    ledger_entries: Mapped[list[LedgerEntry]] = relationship(
        back_populates="payment", passive_deletes=True
    )


class PaymentAttempt(IdMixin, SoftDeleteMixin, Model):
    """One charge sent to one PSP, including fallback attempts.

    ``outcome`` is NULL while the call is in flight. ``psp_transaction_id`` is the
    Stripely charge id or the Adyenta ``pspReference``. The idempotency key is stored
    before the call so a retry reuses it.

    Attributes:
        payment_id (int): Id of the payment.
        psp_id (int | None): Id of the PSP.
        payment_method_token_id (int | None): The token used for the attempt.
        sequence (int): Position of the attempt in the payment, starting at 1.
        idempotency_key (str): Key sent to the PSP, unique per attempt.
        currency (str): ISO 4217 currency code.
        amount_minor (int): Amount in minor units, such as cents.
        outcome (AttemptOutcome | None): How the attempt ended. ``None`` while in flight.
        psp_transaction_id (str | None): The vendor's id for the charge.
        decline_code (str | None): The vendor's reason for a decline.
        error_message (str | None): Free text about what went wrong.
        started_at (datetime.datetime): When the attempt began.
        completed_at (datetime.datetime | None): When the answer came back, or ``None`` while in
            flight.
        payment (Payment): The payment this row belongs to.
        psp (Psp | None): The PSP.
        token (PaymentMethodToken | None): The PSP's token for the card.
        refunds (list[Refund]): The refunds.
        ledger_entries (list[LedgerEntry]): The money movements posted for this row.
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
    ledger_entries: Mapped[list[LedgerEntry]] = relationship(
        back_populates="attempt", passive_deletes=True
    )
