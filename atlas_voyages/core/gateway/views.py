"""Plain-dict views of the models, built inside a unit of work and safe to use after it.

The API layer turns these into its response schemas. Views hold ids, amounts and
statuses, never card data.
"""

from __future__ import annotations

import typing as t

from atlas_voyages.core.gateway.settings import as_utc
from atlas_voyages.models import Payment, PaymentAttempt, PaymentMethod, Refund
from atlas_voyages.models.enums import RefundStatus

_RESERVING = (RefundStatus.PENDING, RefundStatus.UNKNOWN, RefundStatus.SUCCEEDED)


def _when(value: t.Any) -> t.Any:
    """Return a datetime as UTC-aware, or ``None``."""
    return as_utc(value) if value else None


def payment_method_view(method: PaymentMethod, psps: dict[str, str]) -> dict[str, t.Any]:
    """Describe a saved card.

    Args:
        method (PaymentMethod): The card.
        psps (dict[str, str]): Vendor code to what happened when it was tokenized there.

    Returns:
        dict[str, Any]: ``id``, ``brand``, ``last4``, ``exp_month``, ``exp_year``, ``created_at``
            and ``psps``.
    """
    return {
        "id": method.id,
        "brand": method.brand,
        "last4": method.last4,
        "exp_month": method.exp_month,
        "exp_year": method.exp_year,
        "created_at": _when(method.created_at),
        "psps": psps,
    }


def attempt_view(attempt: PaymentAttempt) -> dict[str, t.Any]:
    """Describe one try at one PSP.

    Args:
        attempt (PaymentAttempt): The attempt to show.

    Returns:
        dict[str, Any]: The attempt as a JSON-ready dict.
    """
    return {
        "sequence": attempt.sequence,
        "psp": attempt.psp.code if attempt.psp else None,
        "outcome": attempt.outcome.value if attempt.outcome else None,
        "decline_code": attempt.decline_code,
        "psp_transaction_id": attempt.psp_transaction_id,
        "error_message": attempt.error_message,
        "started_at": _when(attempt.started_at),
        "completed_at": _when(attempt.completed_at),
    }


def refund_view(refund: Refund) -> dict[str, t.Any]:
    """Describe a refund.

    Args:
        refund (Refund): The refund to show.

    Returns:
        dict[str, Any]: The refund as a JSON-ready dict.
    """
    attempt = refund.attempt
    return {
        "id": refund.id,
        "payment_id": attempt.payment_id,
        "status": refund.status.value,
        "amount_minor": refund.amount_minor,
        "currency": refund.currency,
        "psp_refund_id": refund.psp_refund_id,
        "reason": refund.reason,
        "error_message": refund.error_message,
        "created_at": _when(refund.created_at),
    }


def payment_view(payment: Payment) -> dict[str, t.Any]:
    """Describe a payment with its attempts and refunds.

    ``refunded_minor`` counts refunds that succeeded. ``refundable_minor`` is what is
    left to refund, with refunds in flight or unknown held back.

    Args:
        payment (Payment): The payment, with a live session behind it.

    Returns:
        dict[str, Any]: The payment's fields, ``attempts``, ``refunds``, ``refunded_minor`` and
            ``refundable_minor``.
    """
    refunds = sorted(
        (r for attempt in payment.attempts for r in attempt.refunds), key=lambda r: r.id
    )
    taken = any(a.outcome and a.outcome.value == "succeeded" for a in payment.attempts)
    reserved = sum(r.amount_minor for r in refunds if r.status in _RESERVING)

    return {
        "id": payment.id,
        "status": payment.status.value,
        "amount_minor": payment.amount_minor,
        "currency": payment.currency,
        "region": payment.region.value,
        "merchant_reference": payment.merchant_reference,
        "payment_method_id": payment.payment_method_id,
        "requested_psp": payment.requested_psp.code if payment.requested_psp else None,
        "allow_fallback": payment.allow_fallback,
        "deadline_at": _when(payment.deadline_at),
        "created_at": _when(payment.created_at),
        "attempts": [attempt_view(a) for a in payment.attempts],
        "refunds": [refund_view(r) for r in refunds],
        "refunded_minor": sum(r.amount_minor for r in refunds if r.status is RefundStatus.SUCCEEDED),
        "refundable_minor": payment.amount_minor - reserved if taken else 0,
    }
