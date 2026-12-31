"""Charging: PSP selection, attempts, failover, idempotency and unknown outcomes.

How a payment runs
------------------
1. **Open.** In one transaction the idempotency key is looked up. A known key returns
   the stored payment and never charges again. A new one is checked (card, region,
   currency, named PSP, deadline) and saved as ``pending``.
2. **Try a PSP.** In one transaction the next eligible PSP is picked, and an attempt
   is saved with its own idempotency key *before* anything is sent. That row is the
   proof that a call may be in flight.
3. **Call the PSP** outside any transaction, so a slow vendor never holds a database
   lock.
4. **Record.** In one transaction the answer is stored, a health check is added and, if
   the money was taken, the payment is marked ``succeeded`` and the charge is posted
   to the ledger, together.

What an outcome does
--------------------
* ``succeeded``: done.
* ``soft_decline``, ``unavailable``, ``invalid_request``, ``auth_error``: try the next
  PSP, while the deadline has not passed. Each PSP is tried at most once.
* ``hard_decline``: stop. The card is bad, trying elsewhere only adds risk.
* ``unknown``: the vendor may have taken the money. A PSP with idempotent charges is
  sent the same call again, with the same key, a few times. If it is still unknown, or
  the PSP has no idempotency, the payment goes to ``needs_reconciliation``. There is
  no failover and no further retry, because that could charge the card twice.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import logging
import typing as t

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.core.gateway.errors import (
    IdempotencyConflict,
    InvalidRequest,
    NoEligiblePsp,
    NotFound,
    PspUnavailable,
)
from atlas_voyages.core.gateway.settings import Context, as_utc
from atlas_voyages.core.gateway.views import payment_view
from atlas_voyages.core.ledger.service import post_charge
from atlas_voyages.core.psp.selection import eligible_psps
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import ChargeResult
from atlas_voyages.models import (
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    Psp,
    PspHealthCheck,
)
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import PaymentStatus, PspHealthStatus, Region

log = logging.getLogger(__name__)

HEALTH_OF_OUTCOME = {
    O.SUCCEEDED: PspHealthStatus.UP,
    O.SOFT_DECLINE: PspHealthStatus.UP,
    O.HARD_DECLINE: PspHealthStatus.UP,
    O.INVALID_REQUEST: PspHealthStatus.UP,
    O.AUTH_ERROR: PspHealthStatus.DEGRADED,
    O.UNKNOWN: PspHealthStatus.DEGRADED,
    O.UNAVAILABLE: PspHealthStatus.DOWN,
}
"""What each outcome says about the vendor. Only ``unavailable`` marks it ``down``."""

NEXT_PSP_OUTCOMES = frozenset({O.SOFT_DECLINE, O.UNAVAILABLE, O.INVALID_REQUEST, O.AUTH_ERROR})
"""Outcomes after which another PSP is tried."""


@dataclasses.dataclass(frozen=True)
class PaymentRequest:
    """A request to collect money.

    Attributes:
        idempotency_key (str): The caller's key. A repeat returns the first payment.
        payment_method_id (int): The saved card to charge.
        amount_minor (int): Amount in minor units, above zero.
        currency (str): ISO 4217 code in any case.
        region (Region): Where the traffic comes from. Only PSPs serving it are used.
        merchant_reference (str): Atlas's reference, for example a booking number.
        expires_at (datetime.datetime | None): When the fare expires. Failover stops there. Defaults
            to the configured window from now.
        psp (str | None): Code of the PSP the caller wants, if any.
        allow_fallback (bool): Whether other PSPs may be used if the named one cannot take it or
            fails. Without a named PSP this changes nothing.
    """

    idempotency_key: str
    payment_method_id: int
    amount_minor: int
    currency: str
    region: Region
    merchant_reference: str
    expires_at: dt.datetime | None = None
    psp: str | None = None
    allow_fallback: bool = False


@dataclasses.dataclass(frozen=True)
class _Plan:
    """Everything needed to call a PSP, read out of the database beforehand."""

    attempt_id: int
    psp_code: str
    token: str
    amount_minor: int
    currency: str
    reference: str
    key: str
    deadline: dt.datetime


def create_payment(ctx: Context, request: PaymentRequest) -> tuple[dict[str, t.Any], bool]:
    """Collect money, failing over between PSPs until it works or cannot.

    Args:
        ctx (Context): Provides the PSP clients, the clock and the settings.
        request (PaymentRequest): What to collect.

    Returns:
        tuple[dict[str, Any], bool]: ``(payment, created)``. ``created`` is false when the
            idempotency key was seen before: the stored payment is returned and nothing is sent to
            any PSP. The payment's ``status`` says how it ended. A payment that failed is still a
            payment, so this does not raise for declines.

    Raises:
        IdempotencyConflict: The key was used with different parameters.
        InvalidRequest: Unknown PSP code, or a deadline in the past or too far away.
        NotFound: The card does not exist.
        NoEligiblePsp: No PSP can take this card, region and currency right now.
        PspUnavailable: The named PSP cannot take it and ``allow_fallback`` is off.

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
        >>> payment, created = create_payment(ctx, request)
        >>> payment["status"], created
        ('succeeded', True)
        >>> [(a["psp"], a["outcome"]) for a in payment["attempts"]]
        [('stripely', 'succeeded')]

        A second call with the same key returns the first payment and charges nothing:

        >>> again, created = create_payment(ctx, request)
        >>> created, again["id"] == payment["id"]
        (False, True)

        The same key with another amount is refused:

        >>> import dataclasses
        >>> create_payment(ctx, dataclasses.replace(request, amount_minor=2000))
        Traceback (most recent call last):
            ...
        atlas_voyages.core.gateway.errors.IdempotencyConflict: ...
    """
    try:
        payment_id, replay = _open(ctx, request)
    except sa_exc.IntegrityError:
        # Two requests with one key raced and the other committed first. Look again.
        payment_id, replay = _open(ctx, request)

    if replay is not None:
        return replay, False

    _run(ctx, payment_id)
    return get_payment(ctx, payment_id), True


def get_payment(ctx: Context, payment_id: int) -> dict[str, t.Any]:
    """Return a payment with its attempts and refunds.

    Args:
        ctx (Context): Unused, kept so every service takes the context first.
        payment_id (int): The payment's id.

    Returns:
        dict[str, Any]: The payment view.

    Raises:
        NotFound: There is no such payment.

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
        >>> from atlas_voyages.core.payments.service import get_payment
        >>> get_payment(ctx, payment["id"])["status"]
        'succeeded'
        >>> get_payment(ctx, 999)
        Traceback (most recent call last):
            ...
        atlas_voyages.core.gateway.errors.NotFound: ...
    """
    with unit_of_work() as session:
        payment = session.get(Payment, payment_id)

        if payment is None:
            raise NotFound("No such payment.")

        return payment_view(payment)


def _find_by_key(session: sa.orm.Session, key: str) -> Payment | None:
    """Find a payment by its key, deleted ones included. A key is never reused."""
    return session.scalar(
        sa.select(Payment)
        .where(Payment.idempotency_key == key)
        .execution_options(include_deleted=True)
    )


def _deadline(ctx: Context, expires_at: dt.datetime | None, now: dt.datetime) -> dt.datetime:
    """Work out and check the deadline of a new payment."""
    window = dt.timedelta(seconds=ctx.settings.max_window_seconds)

    if expires_at is None:
        return now + dt.timedelta(seconds=ctx.settings.default_window_seconds)

    deadline = as_utc(expires_at)

    if deadline <= now:
        raise InvalidRequest("expires_at must be in the future.")

    if deadline - now > window:
        raise InvalidRequest(f"expires_at is more than {ctx.settings.max_window_seconds} seconds away.")

    return deadline


def _same_request(payment: Payment, request: PaymentRequest, currency: str) -> bool:
    """Say whether a stored payment was made by this same request."""
    return (
        payment.amount_minor == request.amount_minor
        and payment.currency == currency
        and payment.region == request.region
        and payment.merchant_reference == request.merchant_reference
        and payment.payment_method_id == request.payment_method_id
        and (payment.requested_psp.code if payment.requested_psp else None) == request.psp
        and payment.allow_fallback == request.allow_fallback
    )


def _open(ctx: Context, request: PaymentRequest) -> tuple[int, dict[str, t.Any] | None]:
    """Replay a known key, or check and save a new pending payment.

    Returns:
        ``(payment_id, view)`` where ``view`` is set only for a replay.
    """
    currency = request.currency.upper()

    with unit_of_work() as session:
        existing = _find_by_key(session, request.idempotency_key)

        if existing is not None:
            if existing.deleted_at is not None or not _same_request(existing, request, currency):
                raise IdempotencyConflict(
                    "This Idempotency-Key was already used for a different payment."
                )

            return existing.id, payment_view(existing)

        deadline = _deadline(ctx, request.expires_at, ctx.now())

        if session.get(PaymentMethod, request.payment_method_id) is None:
            raise NotFound("No such payment method.")

        requested = None

        if request.psp is not None:
            requested = session.scalar(sa.select(Psp).where(Psp.code == request.psp))

            if requested is None:
                raise InvalidRequest(f"Unknown PSP {request.psp!r}.")

        eligible = eligible_psps(
            session,
            ctx,
            region=request.region,
            currency=currency,
            payment_method_id=request.payment_method_id,
        )

        if not eligible:
            raise NoEligiblePsp("No PSP can take this card, region and currency right now.")

        named_is_out = requested is not None and requested.id not in {psp.id for psp in eligible}

        if named_is_out and not request.allow_fallback:
            raise PspUnavailable(
                f"{requested.code} cannot take this payment now. Set allow_fallback to use another PSP."
            )

        payment = Payment(
            idempotency_key=request.idempotency_key,
            merchant_reference=request.merchant_reference,
            region=request.region,
            payment_method_id=request.payment_method_id,
            requested_psp=requested,
            allow_fallback=request.allow_fallback,
            status=PaymentStatus.PENDING,
            currency=currency,
            amount_minor=request.amount_minor,
            deadline_at=deadline,
        )
        session.add(payment)
        session.flush()
        return payment.id, None


def _run(ctx: Context, payment_id: int) -> None:
    """Try PSPs one after another until the payment is settled."""
    while True:
        plan = _prepare(ctx, payment_id)

        if plan is None:
            return

        started = ctx.monotonic()
        result = _call(ctx, plan)
        latency_ms = int((ctx.monotonic() - started) * 1000)

        if not _record(ctx, plan, result, latency_ms):
            return


def _prepare(ctx: Context, payment_id: int) -> _Plan | None:
    """Pick the next PSP and save the attempt, or settle the payment.

    Returns:
        The plan for the call, or ``None`` when the payment is no longer pending (done, expired or
            out of PSPs).
    """
    with unit_of_work() as session:
        payment = session.get(Payment, payment_id)

        if payment.status is not PaymentStatus.PENDING:
            return None

        if ctx.now() >= as_utc(payment.deadline_at):
            payment.status = PaymentStatus.EXPIRED
            return None

        tried = {attempt.psp_id for attempt in payment.attempts}
        candidates = []

        if payment.payment_method_id is not None:
            candidates = [
                psp
                for psp in eligible_psps(
                    session,
                    ctx,
                    region=payment.region,
                    currency=payment.currency,
                    payment_method_id=payment.payment_method_id,
                )
                if psp.id not in tried
            ]

        requested = payment.requested_psp

        if requested is not None and not payment.allow_fallback:
            candidates = [psp for psp in candidates if psp.id == requested.id]
        elif requested is not None:
            candidates.sort(key=lambda psp: psp.id != requested.id)  # stable: requested first

        if not candidates:
            payment.status = PaymentStatus.FAILED
            return None

        psp = candidates[0]
        token = session.scalar(
            sa.select(PaymentMethodToken).where(
                PaymentMethodToken.payment_method_id == payment.payment_method_id,
                PaymentMethodToken.psp_id == psp.id,
            )
        )
        attempt = PaymentAttempt(
            payment=payment,
            psp=psp,
            token=token,
            sequence=len(payment.attempts) + 1,
            idempotency_key=f"gw-{payment.id}-{len(payment.attempts) + 1}",
            currency=payment.currency,
            amount_minor=payment.amount_minor,
            started_at=ctx.now(),
        )
        session.add(attempt)
        session.flush()

        return _Plan(
            attempt_id=attempt.id,
            psp_code=psp.code,
            token=token.token,
            amount_minor=payment.amount_minor,
            currency=payment.currency,
            reference=payment.merchant_reference,
            key=attempt.idempotency_key,
            deadline=as_utc(payment.deadline_at),
        )


def _call(ctx: Context, plan: _Plan) -> ChargeResult:
    """Send the charge to the PSP, with no transaction open.

    A PSP with no client is ``unavailable``. A client that raises is ``unknown``, since
    money may have moved. After an ``unknown`` answer from a PSP with idempotent charges
    the same call is sent again with the same key, up to ``unknown_replays`` times and
    only before the deadline.
    """
    client = ctx.clients.get(plan.psp_code)

    if client is None:
        return ChargeResult(O.UNAVAILABLE, message="No client is configured for this PSP.")

    def send() -> ChargeResult:
        """Make one charge call and return the vendor answer.

        Returns:
            ChargeResult: The vendor's answer.
        """
        try:
            return client.charge(
                token=plan.token,
                amount_minor=plan.amount_minor,
                currency=plan.currency,
                reference=plan.reference,
                idempotency_key=plan.key,
            )
        except Exception:
            log.exception("charge crashed at %s", plan.psp_code)
            return ChargeResult(O.UNKNOWN, message="client error")

    result = send()
    replays = 0

    while (
        result.outcome is O.UNKNOWN
        and client.idempotent_charges
        and replays < ctx.settings.unknown_replays
        and ctx.now() < plan.deadline
    ):
        replays += 1
        result = send()

    return result


def _record(ctx: Context, plan: _Plan, result: ChargeResult, latency_ms: int) -> bool:
    """Store the PSP's answer and move the payment on.

    Returns:
        ``True`` if another PSP should be tried, ``False`` if the payment is settled.
    """
    with unit_of_work() as session:
        attempt = session.get(PaymentAttempt, plan.attempt_id)
        payment, psp = attempt.payment, attempt.psp
        now = ctx.now()

        attempt.outcome = result.outcome
        attempt.psp_transaction_id = result.transaction_id
        attempt.decline_code = result.decline_code
        attempt.error_message = result.message
        attempt.completed_at = now

        health = HEALTH_OF_OUTCOME[result.outcome]
        session.add(
            PspHealthCheck(
                psp=psp,
                status=health,
                latency_ms=latency_ms,
                error_message=None if health is PspHealthStatus.UP else result.message,
                checked_at=now,
            )
        )

        if result.outcome is O.SUCCEEDED:
            payment.status = PaymentStatus.SUCCEEDED
            post_charge(session, payment=payment, attempt=attempt, psp=psp)
            return False

        if result.outcome is O.HARD_DECLINE:
            payment.status = PaymentStatus.FAILED
            return False

        if result.outcome is O.UNKNOWN:
            payment.status = PaymentStatus.NEEDS_RECONCILIATION
            return False

        return True
