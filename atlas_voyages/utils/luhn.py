"""Luhn checksum and card brand detection."""

from atlas_voyages.constants.cards import CARD_BRAND_PATTERNS, CardBrand

from .pan import normalize_pan


def luhn_valid(pan: str) -> bool:
    """Check a card number with the Luhn checksum.

    This catches typos, not fake numbers, and says nothing about whether the card
    exists.

    Args:
        pan: The card number, possibly with spaces or dashes.

    Returns:
        ``True`` if the number is well formed and its checksum is right.
    """
    digits = normalize_pan(pan)

    if digits is None:
        return False

    total = 0

    for position, char in enumerate(reversed(digits)):
        value = int(char)

        if position % 2 == 1:
            value *= 2

            if value > 9:
                value -= 9

        total += value

    return total % 10 == 0


def detect_brand(pan: str) -> CardBrand | None:
    """Find the card brand from the first digits of a card number.

    Only the prefix is looked at. The Luhn check is not run.

    Args:
        pan: The card number, possibly with spaces or dashes.

    Returns:
        The matching :class:`~atlas_voyages.constants.cards.CardBrand`, or ``None``
        for a malformed number or an unknown prefix.
    """
    digits = normalize_pan(pan)

    if digits is None:
        return None

    for brand, pattern in CARD_BRAND_PATTERNS.items():
        if pattern.match(digits):
            return brand

    return None
