"""Card checks and protection shared by the sandbox processors.

The card number is normalized, checked with Luhn, its brand detected, a keyed
fingerprint made and the number encrypted with AES-256-GCM, using the token id as
associated data. The CVC is checked for presence and then dropped: it is never stored,
logged or returned. The five listed sandbox test cards are exempt from the Luhn check,
because ``4000 0000 0000 5900`` fails it but the contract says it must tokenize.
"""

from __future__ import annotations

import dataclasses
import datetime as dt

from atlas_voyages.constants.sandbox import DEFAULT_BEHAVIOR, TEST_CARDS, CardBehavior
from atlas_voyages.utils.crypto import encrypt, fingerprint
from atlas_voyages.utils.luhn import detect_brand, luhn_valid
from atlas_voyages.utils.pan import normalize_pan

UNKNOWN_BRAND = "unknown"
"""Brand reported when the card number prefix is not recognised."""


class InvalidCardError(ValueError):
    """The card details cannot be tokenized. The message never contains card data."""


@dataclasses.dataclass(frozen=True)
class PreparedCard:
    """A card that passed the checks, ready to store. It holds no plain card number.

    Attributes:
        brand (str): Detected brand, or ``"unknown"``.
        last4 (str): Last four digits.
        exp_month (int): Expiry month.
        exp_year (int): Expiry year.
        fingerprint (str): Keyed duplicate-card detector.
        behavior (CardBehavior): What a charge with this card does.
        ciphertext (bytes): The encrypted card number.
        nonce (bytes): The AES-GCM nonce of ``ciphertext``.
    """

    brand: str
    last4: str
    exp_month: int
    exp_year: int
    fingerprint: str
    behavior: CardBehavior
    ciphertext: bytes
    nonce: bytes


def prepare_card(
    *,
    number: str,
    exp_month: int,
    exp_year: int,
    cvc: str,
    now: int,
    encryption_key: bytes,
    fingerprint_secret: bytes,
    token_id: str,
) -> PreparedCard:
    """Check a card and protect its number.

    Args:
        number (str): The card number, with or without spaces or dashes.
        exp_month (int): Expiry month, 1 to 12.
        exp_year (int): Expiry year, four digits.
        cvc (str): The security code. Only checked for presence.
        now (int): The current Unix time, used for the expiry check.
        encryption_key (bytes): AES-256 key for the stored number.
        fingerprint_secret (bytes): HMAC secret for the fingerprint.
        token_id (str): The id of the token being made. It is the associated data of the encryption,
            so the ciphertext only works for that token.

    Returns:
        PreparedCard: The prepared card.

    Raises:
        InvalidCardError: The number is malformed or fails Luhn (test cards are exempt), the code is
            empty, the month is out of range or the card expired.
    """
    pan = normalize_pan(number)

    if pan is None or (pan not in TEST_CARDS and not luhn_valid(pan)):
        raise InvalidCardError("Your card number is invalid.")

    if not cvc:
        raise InvalidCardError("Your card's security code is missing.")

    today = dt.datetime.fromtimestamp(now, dt.UTC)

    if not 1 <= exp_month <= 12:
        raise InvalidCardError("Your card's expiration month is invalid.")

    if (exp_year, exp_month) < (today.year, today.month):
        raise InvalidCardError("Your card has expired.")

    nonce, ciphertext = encrypt(encryption_key, pan.encode(), token_id.encode())
    brand = detect_brand(pan)

    return PreparedCard(
        brand=brand.value if brand else UNKNOWN_BRAND,
        last4=pan[-4:],
        exp_month=exp_month,
        exp_year=exp_year,
        fingerprint=fingerprint(fingerprint_secret, pan),
        behavior=TEST_CARDS.get(pan, DEFAULT_BEHAVIOR),
        ciphertext=ciphertext,
        nonce=nonce,
    )
