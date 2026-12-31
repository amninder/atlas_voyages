"""Cleaning of card numbers (PANs) before they are checked or hashed."""

from atlas_voyages.constants.cards import PAN_MAX_LENGTH, PAN_MIN_LENGTH, PAN_SEPARATORS

_STRIP_SEPARATORS = str.maketrans("", "", PAN_SEPARATORS)


def normalize_pan(pan: str) -> str | None:
    """Strip separators from a card number and check that it is well formed.

    Args:
        pan (str): The card number as typed, possibly with spaces or dashes.

    Returns:
        str | None: The digits only, or ``None`` if the input is not ASCII digits or its length is
            outside ``PAN_MIN_LENGTH`` to ``PAN_MAX_LENGTH``.

    Example:
        >>> from atlas_voyages.utils.pan import normalize_pan
        >>> normalize_pan("4242 4242-4242 4242")
        '4242424242424242'
        >>> normalize_pan("not a number") is None
        True
    """
    digits = pan.translate(_STRIP_SEPARATORS)

    if not (digits.isascii() and digits.isdigit()):
        return None

    if not PAN_MIN_LENGTH <= len(digits) <= PAN_MAX_LENGTH:
        return None

    return digits
