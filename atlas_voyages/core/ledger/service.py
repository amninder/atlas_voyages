"""Post entries to the append-only ledger.

Postings are done in the same transaction that changes the payment or refund, so a
payment is never marked successful without its charge entry, and the other way round.
The unique constraints on the ledger make a double posting fail loudly.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from atlas_voyages.models import LedgerEntry, Payment, PaymentAttempt, Psp, Refund
from atlas_voyages.models.enums import LedgerEntryType


def post_charge(session: Session, *, payment: Payment, attempt: PaymentAttempt, psp: Psp) -> LedgerEntry:
    """Record money taken by a successful attempt, as a positive entry.

    Args:
        session (Session): The session of the transaction that marks the attempt successful.
        payment (Payment): The payment.
        attempt (PaymentAttempt): The attempt that succeeded.
        psp (Psp): The PSP that took the money.

    Returns:
        LedgerEntry: The new entry, added to the session.
    """
    entry = LedgerEntry(
        entry_type=LedgerEntryType.CHARGE,
        amount_minor=attempt.amount_minor,
        currency=attempt.currency,
        psp_code=psp.code,
        psp=psp,
        payment=payment,
        attempt=attempt,
    )
    session.add(entry)
    return entry


def post_refund(
    session: Session, *, payment: Payment, attempt: PaymentAttempt, refund: Refund, psp: Psp
) -> LedgerEntry:
    """Record money returned by a successful refund, as a negative entry.

    Args:
        session (Session): The session of the transaction that marks the refund successful.
        payment (Payment): The payment.
        attempt (PaymentAttempt): The attempt that was charged.
        refund (Refund): The refund that succeeded.
        psp (Psp): The PSP that returned the money.

    Returns:
        LedgerEntry: The new entry, added to the session.
    """
    entry = LedgerEntry(
        entry_type=LedgerEntryType.REFUND,
        amount_minor=-refund.amount_minor,
        currency=refund.currency,
        psp_code=psp.code,
        psp=psp,
        payment=payment,
        attempt=attempt,
        refund=refund,
    )
    session.add(entry)
    return entry
