"""Refunds: idempotent, capped at what is left, and never sent twice.

How a refund runs
-----------------
1. **Reserve.** In one transaction, with the charged attempt locked, the idempotency key
   is looked up and the amount is checked against what is left. The refund is saved as
   ``pending``, which holds the amount back from any refund that comes next.
2. **Call the PSP** outside any transaction.
3. **Record.** ``succeeded`` posts a negative ledger entry and moves the payment to
   ``partially_refunded`` or ``refunded``. A refusal or a request that never left marks
   the refund ``failed``, which gives the amount back. An ``unknown`` answer marks it
   ``unknown`` and keeps the amount held. Neither vendor can replay a refund, so it is
   never sent again until someone reconciles it.
"""

from __future__ import annotations

import dataclasses
import logging
import typing as t

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.core.gateway.errors import (
    IdempotencyConflict,
    InvalidRequest,
    NotFound,
    NotRefundable,
    RefundTooLarge,
)
from atlas_voyages.core.gateway.settings import Context
from atlas_voyages.core.gateway.views import refund_view
from atlas_voyages.core.ledger.service import post_refund
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import RefundResult
from atlas_voyages.models import Payment, PaymentAttempt, Refund
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import PaymentStatus, RefundStatus

log = logging.getLogger(__name__)

REFUNDABLE = (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED)
"""Payment statuses that can still be refunded."""

RESERVING = (RefundStatus.PENDING, RefundStatus.UNKNOWN, RefundStatus.SUCCEEDED)
"""Refund statuses whose amount is held back from the next refund."""


@dataclasses.dataclass(frozen=True)
class RefundRequest:
    """A request to return money.

    Attributes:
        payment_id (int): The payment to refund.
        idempotency_key (str): The caller's key. A repeat returns the first refund.
        amount_minor (int): How much to return. Always explicit, above zero.
        reason (str | None): Free text for the record.
    """

    payment_id: int
    idempotency_key: str
    amount_minor: int
    reason: str | None = None


@dataclasses.dataclass(frozen=True)
class _Plan:
    """What the PSP call needs, read out of the database beforehand."""

    refund_id: int
    psp_code: str
    transaction_id: str
    amount_minor: int
    currency: str


def create_refund(ctx: Context, request: RefundRequest) -> tuple[dict[str, t.Any], bool]:
    """Refund part or all of a successful payment.

    Args:
        ctx (Context): Provides the PSP clients.
        request (RefundRequest): What to refund.

    Returns:
        tuple[dict[str, Any], bool]: ``(refund, created)``. ``created`` is false when the key was
            seen before: the stored refund is returned and nothing is sent to the PSP, not even
            after an ``unknown`` answer. The refund's ``status`` says how it ended.

    Raises:
        InvalidRequest: The amount is not above zero.
        NotFound: There is no such payment.
        IdempotencyConflict: The key was used for a different refund.
        NotRefundable: The payment was not charged successfully.
        RefundTooLarge: The amount is more than what is left to refund.

    Example:
        >>> from atlas_voyages.core.payments.service import PaymentRequest, create_payment
        >>> from atlas_voyages.models.enums import Region
        >>> request = PaymentRequest(
        ...     idempotency_key="bkg-1",
        ...     payment_method_id=method_id,
        ...     amount_minor=1050,
        ...     currency="USD",
        ...     region=Region.US,
        ...     merchant_reference="BKG-1",
        ... )
        >>> payment, _ = create_payment(ctx, request)
        >>> from atlas_voyages.core.refunds.service import RefundRequest, create_refund
        >>> refund, created = create_refund(ctx, RefundRequest(payment["id"], "refund-1", 400))
        >>> refund["status"], refund["amount_minor"], created
        ('succeeded', 400, True)
        >>> from atlas_voyages.core.payments.service import get_payment
        >>> view = get_payment(ctx, payment["id"])
        >>> view["status"], view["refunded_minor"], view["refundable_minor"]
        ('partially_refunded', 400, 650)

        More than what is left is refused, and nothing is sent to the PSP:

        >>> create_refund(ctx, RefundRequest(payment["id"], "refund-2", 700))
        Traceback (most recent call last):
            ...
        atlas_voyages.core.gateway.errors.RefundTooLarge: ...
    """
    if request.amount_minor < 1:
        raise InvalidRequest("The refund amount must be above zero.")

    try:
        plan, replay = _reserve(request)
    except sa_exc.IntegrityError:
        # Two requests with one key raced and the other committed first. Look again.
        plan, replay = _reserve(request)

    if replay is not None:
        return replay, False

    result = _call(ctx, plan)
    return _record(plan, result), True


def _reserve(request: RefundRequest) -> tuple[_Plan | None, dict[str, t.Any] | None]:
    """Replay a known key, or check the amount and save a pending refund."""
    with unit_of_work() as session:
        existing = session.scalar(
            sa.select(Refund)
            .where(Refund.idempotency_key == request.idempotency_key)
            .execution_options(include_deleted=True)
        )

        if existing is not None:
            same = (
                existing.deleted_at is None
                and existing.attempt.payment_id == request.payment_id
                and existing.amount_minor == request.amount_minor
            )

            if not same:
                raise IdempotencyConflict("This Idempotency-Key was already used for a different refund.")

            return None, refund_view(existing)

        payment = session.get(Payment, request.payment_id)

        if payment is None:
            raise NotFound("No such payment.")

        if payment.status not in REFUNDABLE:
            raise NotRefundable(f"A payment that is {payment.status.value} cannot be refunded.")

        # Lock the charged attempt, so two refunds cannot both see the same remainder.
        attempt = session.scalar(
            sa.select(PaymentAttempt)
            .where(PaymentAttempt.payment_id == payment.id, PaymentAttempt.outcome == O.SUCCEEDED)
            .with_for_update()
        )
        held = session.scalar(
            sa.select(sa.func.coalesce(sa.func.sum(Refund.amount_minor), 0)).where(
                Refund.payment_attempt_id == attempt.id, Refund.status.in_(RESERVING)
            )
        )
        remaining = attempt.amount_minor - held

        if request.amount_minor > remaining:
            raise RefundTooLarge(f"The refund is more than the {remaining} left to refund.")

        refund = Refund(
            attempt=attempt,
            idempotency_key=request.idempotency_key,
            status=RefundStatus.PENDING,
            currency=attempt.currency,
            amount_minor=request.amount_minor,
            reason=request.reason,
        )
        session.add(refund)
        session.flush()

        return (
            _Plan(
                refund_id=refund.id,
                psp_code=attempt.psp.code,
                transaction_id=attempt.psp_transaction_id,
                amount_minor=refund.amount_minor,
                currency=refund.currency,
            ),
            None,
        )


def _call(ctx: Context, plan: _Plan) -> RefundResult:
    """Send the refund to the PSP, with no transaction open. It is sent once."""
    client = ctx.clients.get(plan.psp_code)

    if client is None:
        return RefundResult(O.UNAVAILABLE, message="No client is configured for this PSP.")

    try:
        return client.refund(
            transaction_id=plan.transaction_id, amount_minor=plan.amount_minor, currency=plan.currency
        )
    except Exception:
        log.exception("refund crashed at %s", plan.psp_code)
        return RefundResult(O.UNKNOWN, message="client error")


def _record(plan: _Plan, result: RefundResult) -> dict[str, t.Any]:
    """Store the PSP's answer, post the ledger entry and update the payment."""
    with unit_of_work() as session:
        refund = session.get(Refund, plan.refund_id)
        attempt = refund.attempt
        payment = attempt.payment
        refund.error_message = result.message

        if result.succeeded:
            refund.status = RefundStatus.SUCCEEDED
            refund.psp_refund_id = result.refund_id
            session.flush()
            post_refund(session, payment=payment, attempt=attempt, refund=refund, psp=attempt.psp)
            total = session.scalar(
                sa.select(sa.func.sum(Refund.amount_minor)).where(
                    Refund.payment_attempt_id == attempt.id, Refund.status == RefundStatus.SUCCEEDED
                )
            )
            payment.status = (
                PaymentStatus.REFUNDED if total >= attempt.amount_minor else PaymentStatus.PARTIALLY_REFUNDED
            )
        elif result.outcome is O.UNKNOWN:
            refund.status = RefundStatus.UNKNOWN
        else:
            refund.status = RefundStatus.FAILED

        session.flush()
        return refund_view(refund)
