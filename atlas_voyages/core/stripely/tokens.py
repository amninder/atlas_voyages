"""Stripely card tokenization.

The checks and the protection of the card number are shared with the other sandbox
processors, see :mod:`atlas_voyages.core.sandbox.cards`.
"""

from __future__ import annotations

import typing as t

from atlas_voyages.constants.stripely import TOKEN_PREFIX
from atlas_voyages.core.sandbox.cards import InvalidCardError, prepare_card
from atlas_voyages.models.stripely import StripelyToken

from .errors import InvalidRequestError
from .ids import new_id
from .settings import Context
from .uow import unit_of_work


def create_token(
    ctx: Context, *, number: str, exp_month: int, exp_year: int, cvc: str
) -> dict[str, t.Any]:
    """Tokenize a card.

    Tokenization succeeds even for test cards that decline later. Decline and
    failure behaviour is decided here from the number but only happens when the
    token is charged.

    Args:
        ctx (Context): Provides the clock, the encryption key and the fingerprint secret.
        number (str): The card number, with or without spaces or dashes.
        exp_month (int): Expiry month, 1 to 12.
        exp_year (int): Expiry year, four digits.
        cvc (str): The security code. Only checked for presence.

    Returns:
        dict[str, Any]: The ``Token`` object: ``id``, ``object``, ``brand``, ``last4`` and
            ``created``.

    Raises:
        InvalidRequestError: The number is malformed or fails the Luhn check (the listed sandbox
            test cards are exempt), the code is empty, the month is out of range or the card has
            expired.

    Example:
        >>> from atlas_voyages.core.stripely.tokens import create_token
        >>> token = create_token(stripely_ctx, number="4242424242424242", exp_month=8, exp_year=2029, cvc="123")
        >>> token["object"], token["brand"], token["last4"]
        ('token', 'visa', '4242')
    """
    now = int(ctx.now())
    token_id = new_id(TOKEN_PREFIX)

    try:
        card = prepare_card(
            number=number,
            exp_month=exp_month,
            exp_year=exp_year,
            cvc=cvc,
            now=now,
            encryption_key=ctx.settings.encryption_key,
            fingerprint_secret=ctx.settings.fingerprint_secret,
            token_id=token_id,
        )
    except InvalidCardError as error:
        raise InvalidRequestError(str(error)) from None

    token = StripelyToken(
        id=token_id,
        brand=card.brand,
        last4=card.last4,
        exp_month=card.exp_month,
        exp_year=card.exp_year,
        fingerprint=card.fingerprint,
        behavior=card.behavior,
        pan_ciphertext=card.ciphertext,
        pan_nonce=card.nonce,
        created=now,
    )

    with unit_of_work() as session:
        session.add(token)
        session.flush()

        return {
            "id": token.id,
            "object": "token",
            "brand": token.brand,
            "last4": token.last4,
            "created": token.created,
        }
