"""Save a card as one token alias per PSP.

A PSP token only works at the PSP that issued it, so a payment can only fail over to a
PSP that already holds a token for the card. That is why the card is tokenized at every
enabled PSP up front. The card number and the security code live in memory for the
length of the calls and are never written down, logged or returned.
"""

from __future__ import annotations

import logging
import typing as t

import sqlalchemy as sa

from atlas_voyages.core.gateway.errors import CardRejected, UpstreamUnavailable
from atlas_voyages.core.gateway.settings import Context
from atlas_voyages.core.gateway.views import payment_method_view
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import CardDetails, TokenResult
from atlas_voyages.models import PaymentMethod, PaymentMethodToken, Psp
from atlas_voyages.models.enums import AttemptOutcome

log = logging.getLogger(__name__)
UNKNOWN_BRAND = "unknown"


def _tokenize(ctx: Context, code: str, card: CardDetails) -> TokenResult:
    """Tokenize at one PSP. A client that raises is reported as ``UNKNOWN``, with no details."""
    try:
        return ctx.clients[code].tokenize(card)
    except Exception:
        log.exception("tokenize failed at %s", code)  # the card is not in the exception
        return TokenResult(AttemptOutcome.UNKNOWN, message="client error")


def create_payment_method(ctx: Context, card: CardDetails) -> dict[str, t.Any]:
    """Tokenize a card at every enabled PSP and save the tokens.

    The card is saved if at least one PSP issued a token. The answer says what happened
    at each PSP, so a caller can see that a fallback is not available for this card.

    Args:
        ctx (Context): Provides the PSP clients.
        card (CardDetails): The card. It is not stored.

    Returns:
        The saved card: ``id``, ``brand``, ``last4``, expiry and ``psps``, a dict of vendor code to
            ``"succeeded"`` or the reason there is no token.

    Raises:
        CardRejected: Every PSP that answered refused the card details.
        UpstreamUnavailable: No PSP issued a token and not all of them refused the card.

    Example:
        >>> from atlas_voyages.core.payment_methods.service import create_payment_method
        >>> from atlas_voyages.integrations import CardDetails
        >>> view = create_payment_method(ctx, CardDetails("4242424242424242", 8, 2029, "123"))
        >>> view["brand"], view["last4"]
        ('visa', '4242')
        >>> view["psps"]
        {'stripely': 'succeeded', 'adyenta': 'succeeded'}
        >>> "4242424242424242" in repr(view)
        False
    """
    with unit_of_work() as session:
        psps = [
            (psp.id, psp.code)
            for psp in session.scalars(
                sa.select(Psp).where(Psp.is_enabled.is_(True)).order_by(Psp.priority, Psp.id)
            )
            if psp.code in ctx.clients
        ]

    results = {code: _tokenize(ctx, code, card) for _, code in psps}
    issued = {code: result for code, result in results.items() if result.succeeded}

    if not issued:
        outcomes = {result.outcome for result in results.values()}

        if outcomes == {AttemptOutcome.INVALID_REQUEST}:
            raise CardRejected(next(iter(results.values())).message or "The card was refused.")

        raise UpstreamUnavailable("No PSP could tokenize the card. Try again later.")

    first = next(iter(issued.values()))
    ids = {code: psp_id for psp_id, code in psps}

    with unit_of_work() as session:
        method = PaymentMethod(
            brand=first.brand or UNKNOWN_BRAND,
            last4=first.last4 or card.number[-4:],
            exp_month=card.exp_month,
            exp_year=card.exp_year,
        )
        session.add(method)
        session.add_all(
            PaymentMethodToken(payment_method=method, psp_id=ids[code], token=result.token)
            for code, result in issued.items()
        )
        session.flush()

        return payment_method_view(
            method,
            {
                code: "succeeded" if result.succeeded else result.outcome.value
                for code, result in results.items()
            },
        )
