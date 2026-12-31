"""Charges, with idempotent replay.

How a charge ends depends on the card behind the token (see ``TEST_CARDS``):

* success: a charge is stored and answered with 201;
* decline: answered with 402 and nothing is charged;
* ``api_error`` and ``hang``: answered with 500 and nothing is charged. The
  contract says the outcome of a 500 is unknown, so these answers are not
  remembered under an ``Idempotency-Key``.

A 201 and a 402 are stored under the ``Idempotency-Key`` and replayed unchanged for
24 hours, even if the replay carries different parameters.
"""

from __future__ import annotations

import typing as t

import sqlalchemy.exc as sa_exc
import sqlalchemy.orm as sa_orm

from atlas_voyages.constants.stripely import (
    CHARGE_PREFIX,
    IDEMPOTENCY_TTL_SECONDS,
    STATUS_SUCCEEDED,
    SUPPORTED_CURRENCIES,
    TOKEN_PREFIX,
    CardBehavior,
)
from atlas_voyages.models.stripely import (
    StripelyCharge,
    StripelyIdempotencyKey,
    StripelyToken,
)

from .errors import (
    DECLINE_BEHAVIORS,
    ApiError,
    CardDeclinedError,
    InvalidRequestError,
    NotFoundError,
    Reply,
)
from .ids import new_id
from .settings import Context
from .uow import unit_of_work


def charge_body(charge: StripelyCharge) -> dict[str, t.Any]:
    """Return the ``Charge`` object for a stored charge.

    Args:
        charge: The charge row.

    Returns:
        The JSON body of the contract's ``Charge`` schema.
    """
    return {
        "id": charge.id,
        "object": "charge",
        "status": charge.status,
        "amount": charge.amount,
        "currency": charge.currency,
        "source": charge.source,
        "reference": charge.reference,
        "created": charge.created,
    }


def create_charge(
    ctx: Context,
    *,
    amount: int,
    currency: str,
    source: str,
    reference: str,
    idempotency_key: str | None = None,
) -> Reply:
    """Charge a Stripely token.

    Args:
        ctx: Provides the clock and the sleep used by the ``hang`` card.
        amount: Minor units, at least 1.
        currency: Lowercase ISO 4217, ``usd`` or ``gbp``.
        source: A ``tok_st_...`` token from :func:`~.tokens.create_token`.
        reference: The caller's reference, for example a booking reference.
        idempotency_key: Optional replay key.

    Returns:
        ``Reply(201, charge)`` on success, ``Reply(402, error)`` on a decline, or the
        stored reply when the key was already used in the last 24 hours.

    Raises:
        InvalidRequestError: Unsupported currency, bad amount, or an unknown or
            non-Stripely token.
        ApiError: The card simulates a processor failure.
    """
    now = int(ctx.now())

    with unit_of_work() as session:
        if idempotency_key is not None:
            stored = _stored_reply(session, idempotency_key, now)

            if stored is not None:
                return stored

        _validate(amount, currency)
        token = session.get(StripelyToken, source) if source.startswith(TOKEN_PREFIX) else None

        if token is None:
            raise InvalidRequestError("No such token, or it is not a Stripely token.")

        if token.behavior is CardBehavior.API_ERROR:
            raise ApiError

        if token.behavior is CardBehavior.HANG:
            session.rollback()  # do not hold a transaction open while hanging
            ctx.sleep(ctx.settings.hang_seconds)
            raise ApiError

        charge: StripelyCharge | None = None

        if token.behavior in DECLINE_BEHAVIORS:
            error = CardDeclinedError(token.behavior)
            reply = Reply(error.status_code, error.body())
        else:
            charge = StripelyCharge(
                id=new_id(CHARGE_PREFIX),
                source=token.id,
                amount=amount,
                currency=currency,
                reference=reference,
                status=STATUS_SUCCEEDED,
                created=now,
            )
            reply = Reply(201, charge_body(charge))

        return _persist(session, charge, idempotency_key, reply, now)


def get_charge(ctx: Context, charge_id: str) -> dict[str, t.Any]:
    """Retrieve a charge.

    Args:
        ctx: Unused here, kept so every service takes the context first.
        charge_id: A ``ch_...`` id.

    Returns:
        The ``Charge`` object.

    Raises:
        NotFoundError: There is no such charge.
    """
    with unit_of_work() as session:
        charge = session.get(StripelyCharge, charge_id)

        if charge is None:
            raise NotFoundError(f"No such charge: '{charge_id}'.")

        return charge_body(charge)


def _validate(amount: int, currency: str) -> None:
    """Raise ``InvalidRequestError`` for a bad amount or an unsupported currency."""
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise InvalidRequestError("Amount must be a positive integer in minor units.")

    if currency not in SUPPORTED_CURRENCIES:
        supported = ", ".join(sorted(SUPPORTED_CURRENCIES))
        raise InvalidRequestError(f"Unsupported currency. Supported: {supported}.")


def _stored_reply(session: sa_orm.Session, key: str, now: int) -> Reply | None:
    """Return the reply stored under ``key``, or ``None`` if there is none or it expired."""
    row = session.get(StripelyIdempotencyKey, key)

    if row is None:
        return None

    if row.created + IDEMPOTENCY_TTL_SECONDS <= now:
        session.delete(row)
        session.flush()
        return None

    return Reply(row.status_code, dict(row.response))


def _persist(
    session: sa_orm.Session,
    charge: StripelyCharge | None,
    key: str | None,
    reply: Reply,
    now: int,
) -> Reply:
    """Store the charge and the idempotency row, and return the reply to send.

    If another request used the same key at the same moment, the unique key makes
    this transaction fail. It is rolled back, so no second charge exists, and the
    winner's reply is returned instead.
    """
    if charge is not None:
        session.add(charge)
        session.flush()

    if key is None:
        return reply

    session.add(
        StripelyIdempotencyKey(
            key=key,
            status_code=reply.status_code,
            response=reply.body,
            charge_id=charge.id if charge is not None else None,
            created=now,
        )
    )

    try:
        session.flush()
    except sa_exc.IntegrityError:
        session.rollback()
        winner = _stored_reply(session, key, now)

        if winner is None:
            raise

        return winner

    return reply

