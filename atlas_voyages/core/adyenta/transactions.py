"""``AuthoriseAndCapture``, ``RefundTransaction`` and ``GetTransactionStatus``.

Adyenta has **no idempotency**: every accepted ``AuthoriseAndCapture`` creates a new,
distinct transaction, even an identical retry with the same ``merchantReference``.
Duplicate submission is the merchant's problem to prevent.

How a charge ends depends on the card behind the token:

* success: ``AUTHORISED``;
* refusal: ``REFUSED`` with a refusal code. It is still HTTP 200 and still a stored
  transaction with its own ``pspReference``;
* ``api_error`` and ``hang``: fault ``[905]``, nothing stored.
"""

from __future__ import annotations

import datetime as dt

import sqlalchemy as sa

from atlas_voyages.constants.adyenta import (
    KIND_AUTHORISATION,
    KIND_REFUND,
    PROCESSED_AT_FORMAT,
    REFUSALS,
    RESULT_AUTHORISED,
    RESULT_REFUNDED,
    RESULT_REFUSED,
    TOKEN_PREFIX,
)
from atlas_voyages.constants.sandbox import CardBehavior
from atlas_voyages.core.sandbox.uow import unit_of_work
from atlas_voyages.models.adyenta import AdyentaToken, AdyentaTransaction

from .amounts import format_amount, parse_amount
from .errors import InternalFault, ValidationFault
from .ids import new_psp_reference
from .settings import Context

_CET = dt.timezone(dt.timedelta(hours=1), "CET")
"""The sandbox reports times in CET, as in the guide's example."""

_REFUSAL_FOR = {
    CardBehavior.INSUFFICIENT_FUNDS: "51",
    CardBehavior.STOLEN_CARD: "43",
}


def _text(value: object, name: str) -> str:
    """Return a required text field or raise ``ValidationFault``."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationFault(f"{name} is required.")

    return value.strip()


def _amount(fields: dict[str, object]) -> tuple[int, str]:
    """Read and check the ``amount`` element."""
    amount = fields.get("amount")

    if not isinstance(amount, dict):
        raise ValidationFault("amount is required.")

    return parse_amount(amount.get("value"), amount.get("currency"))


def _processed_at(now: int) -> str:
    """Format a Unix time as ``DD/MM/YYYY HH:mm:ss CET``."""
    return dt.datetime.fromtimestamp(now, _CET).strftime(PROCESSED_AT_FORMAT)


def authorise_and_capture(ctx: Context, fields: dict[str, object]) -> dict[str, str]:
    """Charge a card token.

    Args:
        ctx (Context): Provides the clock and the sleep used by the ``hang`` card.
        fields (dict[str, object]): The request element as a dict: ``merchantAccount``,
            ``merchantReference``, ``amount`` (``value``, ``currency``) and ``cardToken``.

    Returns:
        dict[str, str]: ``pspReference``, ``resultCode`` and ``processedAt`` when authorised, or
            ``pspReference``, ``resultCode``, ``refusalCode`` and ``refusalReason`` when refused.

    Raises:
        ValidationFault: A field is missing or bad, or the token is unknown or is not an Adyenta
            token.
        InternalFault: The card simulates a system error.

    Example:
        >>> from atlas_voyages.core.adyenta.tokens import create_card_token
        >>> from atlas_voyages.core.adyenta.transactions import authorise_and_capture
        >>> card_fields = {"number": "4242424242424242", "expiryMonth": "8", "expiryYear": "2029", "cvc": "123"}
        >>> token = create_card_token(adyenta_ctx, merchant_account="AtlasVoyages", card=card_fields)["cardToken"]
        >>> charge = authorise_and_capture(adyenta_ctx, {
        ...     "merchantAccount": "AtlasVoyages", "merchantReference": "BKG-1", "cardToken": token,
        ...     "amount": {"value": "10.50", "currency": "USD"},
        ... })
        >>> charge["resultCode"]
        'AUTHORISED'
    """
    merchant_account = _text(fields.get("merchantAccount"), "merchantAccount")
    merchant_reference = _text(fields.get("merchantReference"), "merchantReference")
    amount_minor, currency = _amount(fields)
    card_token = _text(fields.get("cardToken"), "cardToken")
    now = int(ctx.now())

    with unit_of_work() as session:
        token = session.get(AdyentaToken, card_token) if card_token.startswith(TOKEN_PREFIX) else None

        if token is None:
            raise ValidationFault("unknown or non-Adyenta card token.")

        if token.behavior is CardBehavior.API_ERROR:
            raise InternalFault

        if token.behavior is CardBehavior.HANG:
            session.rollback()  # do not hold a transaction open while hanging
            ctx.sleep(ctx.settings.hang_seconds)
            raise InternalFault

        refusal_code = _REFUSAL_FOR.get(token.behavior)
        transaction = AdyentaTransaction(
            psp_reference=new_psp_reference(),
            kind=KIND_AUTHORISATION,
            result_code=RESULT_REFUSED if refusal_code else RESULT_AUTHORISED,
            merchant_account=merchant_account,
            merchant_reference=merchant_reference,
            amount_minor=amount_minor,
            currency=currency,
            card_token=token.id,
            refusal_code=refusal_code,
            refusal_reason=REFUSALS[refusal_code] if refusal_code else None,
            created=now,
        )
        session.add(transaction)
        session.flush()

        if refusal_code:
            return {
                "pspReference": transaction.psp_reference,
                "resultCode": transaction.result_code,
                "refusalCode": refusal_code,
                "refusalReason": transaction.refusal_reason,
            }

        return {
            "pspReference": transaction.psp_reference,
            "resultCode": transaction.result_code,
            "processedAt": _processed_at(now),
        }


def refund_transaction(ctx: Context, fields: dict[str, object]) -> dict[str, str]:
    """Refund all or part of an authorised charge.

    The amount is required, because Adyenta does not infer full refunds. The charge
    row is locked while the refund is checked, so two refunds made at the same time
    cannot together refund more than the charge.

    Args:
        ctx (Context): Provides the clock.
        fields (dict[str, object]): The request element as a dict: ``merchantAccount``,
            ``originalPspReference`` and ``amount`` (``value``, ``currency``).

    Returns:
        dict[str, str]: ``pspReference`` (new, for the refund itself) and ``resultCode``
            ``REFUNDED``.

    Raises:
        ValidationFault: A field is missing or bad, the original reference is unknown, is not an
            authorised charge, has another currency, or the amount is more than what is left to
            refund.

    Example:
        >>> from atlas_voyages.core.adyenta.tokens import create_card_token
        >>> from atlas_voyages.core.adyenta.transactions import authorise_and_capture
        >>> card_fields = {"number": "4242424242424242", "expiryMonth": "8", "expiryYear": "2029", "cvc": "123"}
        >>> token = create_card_token(adyenta_ctx, merchant_account="AtlasVoyages", card=card_fields)["cardToken"]
        >>> charge = authorise_and_capture(adyenta_ctx, {
        ...     "merchantAccount": "AtlasVoyages", "merchantReference": "BKG-1", "cardToken": token,
        ...     "amount": {"value": "10.50", "currency": "USD"},
        ... })
        >>> from atlas_voyages.core.adyenta.transactions import refund_transaction
        >>> refund = refund_transaction(adyenta_ctx, {
        ...     "merchantAccount": "AtlasVoyages", "originalPspReference": charge["pspReference"],
        ...     "amount": {"value": "4.00", "currency": "USD"},
        ... })
        >>> refund["pspReference"] != charge["pspReference"]
        True
    """
    merchant_account = _text(fields.get("merchantAccount"), "merchantAccount")
    original_reference = _text(fields.get("originalPspReference"), "originalPspReference")
    amount_minor, currency = _amount(fields)

    with unit_of_work() as session:
        original = session.scalar(
            sa.select(AdyentaTransaction)
            .where(
                AdyentaTransaction.psp_reference == original_reference,
                AdyentaTransaction.kind == KIND_AUTHORISATION,
                AdyentaTransaction.result_code == RESULT_AUTHORISED,
            )
            .with_for_update()
        )

        if original is None:
            raise ValidationFault("unknown originalPspReference, or it is not an authorised charge.")

        if currency != original.currency:
            raise ValidationFault("refund currency must match the original transaction.")

        remaining = original.amount_minor - _refunded(session, original)

        if amount_minor > remaining:
            raise ValidationFault(
                "refund is more than the remaining refundable amount "
                f"({format_amount(remaining)} {original.currency})."
            )

        refund = AdyentaTransaction(
            psp_reference=new_psp_reference(),
            kind=KIND_REFUND,
            result_code=RESULT_REFUNDED,
            merchant_account=merchant_account,
            merchant_reference=original.merchant_reference,
            amount_minor=amount_minor,
            currency=currency,
            original_psp_reference=original.psp_reference,
            created=int(ctx.now()),
        )
        session.add(refund)
        session.flush()

        return {"pspReference": refund.psp_reference, "resultCode": refund.result_code}


def get_transaction_status(ctx: Context, fields: dict[str, object]) -> dict[str, str]:
    """Return the ``resultCode`` of a transaction.

    A charge shows ``REFUNDED`` once it has been refunded in full, and ``AUTHORISED``
    while it is only partly refunded. A refund shows ``REFUNDED``.

    Args:
        ctx (Context): Unused here, kept so every operation takes the context first.
        fields (dict[str, object]): The request element as a dict with ``pspReference``.

    Returns:
        dict[str, str]: ``pspReference`` and ``resultCode``.

    Raises:
        ValidationFault: The reference is missing or unknown.

    Example:
        >>> from atlas_voyages.core.adyenta.tokens import create_card_token
        >>> from atlas_voyages.core.adyenta.transactions import authorise_and_capture
        >>> card_fields = {"number": "4242424242424242", "expiryMonth": "8", "expiryYear": "2029", "cvc": "123"}
        >>> token = create_card_token(adyenta_ctx, merchant_account="AtlasVoyages", card=card_fields)["cardToken"]
        >>> charge = authorise_and_capture(adyenta_ctx, {
        ...     "merchantAccount": "AtlasVoyages", "merchantReference": "BKG-1", "cardToken": token,
        ...     "amount": {"value": "10.50", "currency": "USD"},
        ... })
        >>> from atlas_voyages.core.adyenta.transactions import get_transaction_status
        >>> get_transaction_status(adyenta_ctx, {"pspReference": charge["pspReference"]})["resultCode"]
        'AUTHORISED'
    """
    reference = _text(fields.get("pspReference"), "pspReference")

    with unit_of_work() as session:
        transaction = session.get(AdyentaTransaction, reference)

        if transaction is None:
            raise ValidationFault("unknown pspReference.")

        result = transaction.result_code

        if result == RESULT_AUTHORISED and _refunded(session, transaction) >= transaction.amount_minor:
            result = RESULT_REFUNDED

        return {"pspReference": transaction.psp_reference, "resultCode": result}


def _refunded(session: sa.orm.Session, charge: AdyentaTransaction) -> int:
    """Return the minor units already refunded against ``charge``."""
    return session.scalar(
        sa.select(sa.func.coalesce(sa.func.sum(AdyentaTransaction.amount_minor), 0)).where(
            AdyentaTransaction.original_psp_reference == charge.psp_reference
        )
    )
