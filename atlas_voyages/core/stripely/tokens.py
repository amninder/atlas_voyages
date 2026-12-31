"""Card tokenization.

The card number is normalized, its brand detected, a keyed fingerprint made and the
number stored AES-256-GCM encrypted with the token id as associated data. The CVC is
checked for presence and then dropped: it is never stored, logged or returned.

The Luhn checksum is enforced, so a mistyped number is refused. The one exception
is the listed sandbox test cards: ``4000 0000 0000 5900`` fails Luhn but the contract
requires it to tokenize and then hang when charged.
"""

from __future__ import annotations

import datetime as dt
import typing as t

from atlas_voyages.constants.stripely import DEFAULT_BEHAVIOR, TEST_CARDS, TOKEN_PREFIX
from atlas_voyages.models.stripely import StripelyToken
from atlas_voyages.utils.crypto import encrypt, fingerprint
from atlas_voyages.utils.luhn import detect_brand, luhn_valid
from atlas_voyages.utils.pan import normalize_pan

from .errors import InvalidRequestError
from .ids import new_id
from .settings import Context
from .uow import unit_of_work

UNKNOWN_BRAND = "unknown"
"""Brand reported when the card number prefix is not recognised."""


def create_token(
    ctx: Context, *, number: str, exp_month: int, exp_year: int, cvc: str
) -> dict[str, t.Any]:
    """Tokenize a card.

    Tokenization succeeds even for test cards that decline later. Decline and
    failure behaviour is decided here from the number but only happens when the
    token is charged.

    Args:
        ctx: Provides the clock, the encryption key and the fingerprint secret.
        number: The card number, with or without spaces or dashes.
        exp_month: Expiry month, 1 to 12.
        exp_year: Expiry year, four digits.
        cvc: The security code. Only checked for presence.

    Returns:
        The ``Token`` object: ``id``, ``object``, ``brand``, ``last4`` and ``created``.

    Raises:
        InvalidRequestError: The number is malformed or fails the Luhn check (the
            listed sandbox test cards are exempt), the code is empty, the month
            is out of range or the card has expired.
    """
    pan = normalize_pan(number)

    if pan is None or (pan not in TEST_CARDS and not luhn_valid(pan)):
        raise InvalidRequestError("Your card number is invalid.")

    if not cvc:
        raise InvalidRequestError("Your card's security code is missing.")

    now = int(ctx.now())
    today = dt.datetime.fromtimestamp(now, dt.UTC)

    if not 1 <= exp_month <= 12:
        raise InvalidRequestError("Your card's expiration month is invalid.")

    if (exp_year, exp_month) < (today.year, today.month):
        raise InvalidRequestError("Your card has expired.")

    token_id = new_id(TOKEN_PREFIX)
    nonce, ciphertext = encrypt(ctx.settings.encryption_key, pan.encode(), token_id.encode())
    brand = detect_brand(pan)

    token = StripelyToken(
        id=token_id,
        brand=brand.value if brand else UNKNOWN_BRAND,
        last4=pan[-4:],
        exp_month=exp_month,
        exp_year=exp_year,
        fingerprint=fingerprint(ctx.settings.fingerprint_secret, pan),
        behavior=TEST_CARDS.get(pan, DEFAULT_BEHAVIOR),
        pan_ciphertext=ciphertext,
        pan_nonce=nonce,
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
