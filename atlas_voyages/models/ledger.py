"""The ledger: an append-only record of every money movement.

Finance reads this table, not the payment tables. "How much did we take today, net of
refunds, across all vendors and currencies" is a sum of ``amount_minor`` grouped by
currency. Each entry is signed: money in is positive (a charge), money out is
negative (a refund or a fee).

Entries are never updated, never soft-deleted and never purged. A correction is a new
entry. The links to the payment, attempt, refund and PSP are ``SET NULL`` so entries
outlive those rows, and the ledger keeps its own copy of the PSP code for that reason.
"""

from __future__ import annotations

import datetime as dt
import typing as t

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model
from .enums import LedgerEntryType
from .mixins import BIG_ID, IdMixin, enum_type

if t.TYPE_CHECKING:
    from .payment import Payment, PaymentAttempt
    from .psp import Psp
    from .refund import Refund


class LedgerImmutableError(Exception):
    """A ledger entry was changed or deleted. Post a correcting entry instead."""


class LedgerEntry(IdMixin, Model):
    """One money movement, in minor units of one currency.

    A charge must be positive and a refund or fee negative. An attempt has at most one
    charge entry, and a refund has at most one entry of each type, so a retried posting
    cannot double-count. An attempt can have many refund entries, one per partial refund.

    Attributes:
        entry_type (LedgerEntryType): ``charge``, ``refund`` or ``fee``.
        amount_minor (int): Amount in minor units, such as cents.
        currency (str): ISO 4217 currency code.
        psp_code (str): Code of the PSP, copied so the ledger stands alone.
        psp_id (int | None): Id of the PSP.
        payment_id (int | None): Id of the payment.
        payment_attempt_id (int | None): Id of the attempt that caused the entry.
        refund_id (int | None): Id of the refund.
        occurred_at (datetime.datetime): When the money moved.
        psp (Psp | None): The PSP.
        payment (Payment | None): The payment this row belongs to.
        attempt (PaymentAttempt | None): The payment attempt that was charged.
        refund (Refund | None): The refund.
    """

    __table_args__ = (
        sa.CheckConstraint(
            "(entry_type = 'charge' AND amount_minor > 0)"
            " OR (entry_type IN ('refund', 'fee') AND amount_minor < 0)",
            name="sign_matches_type",
        ),
        sa.Index(
            "uq_ledger_entry_one_charge_per_attempt",
            "payment_attempt_id",
            unique=True,
            postgresql_where=sa.text("entry_type = 'charge'"),
            sqlite_where=sa.text("entry_type = 'charge'"),
        ),
        sa.UniqueConstraint("refund_id", "entry_type"),
    )

    entry_type: Mapped[LedgerEntryType] = mapped_column(enum_type(LedgerEntryType))
    amount_minor: Mapped[int] = mapped_column(sa.BigInteger)
    currency: Mapped[str] = mapped_column(sa.String(3), index=True)
    psp_code: Mapped[str] = mapped_column(sa.String(32), index=True)
    psp_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="SET NULL")
    )
    payment_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("payment.id", ondelete="SET NULL"), index=True
    )
    payment_attempt_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("payment_attempt.id", ondelete="SET NULL")
    )
    refund_id: Mapped[int | None] = mapped_column(
        BIG_ID, sa.ForeignKey("refund.id", ondelete="SET NULL")
    )
    occurred_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), index=True
    )

    psp: Mapped[Psp | None] = relationship(passive_deletes=True)
    payment: Mapped[Payment | None] = relationship(back_populates="ledger_entries")
    attempt: Mapped[PaymentAttempt | None] = relationship(back_populates="ledger_entries")
    refund: Mapped[Refund | None] = relationship(back_populates="ledger_entries")


@event.listens_for(LedgerEntry, "before_update")
@event.listens_for(LedgerEntry, "before_delete")
def _refuse_changes(*_: object) -> None:
    """Refuse to update or delete a ledger entry through the ORM."""
    raise LedgerImmutableError("Ledger entries are append-only. Post a correcting entry.")
