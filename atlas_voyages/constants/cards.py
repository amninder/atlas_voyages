"""Constants for payment card numbers (PANs)."""

import re
from enum import StrEnum

PAN_MIN_LENGTH = 13
"""Shortest accepted card number, in digits."""

PAN_MAX_LENGTH = 19
"""Longest accepted card number, in digits."""

PAN_SEPARATORS = " -"
"""Characters people type between digit groups. They are stripped before any check."""


class CardBrand(StrEnum):
    """Card brands that can be recognised from the first digits (the BIN)."""

    VISA = "visa"
    MASTERCARD = "mastercard"
    AMEX = "amex"
    DISCOVER = "discover"


CARD_BRAND_PATTERNS: dict[CardBrand, re.Pattern[str]] = {
    CardBrand.VISA: re.compile(r"^4"),
    CardBrand.MASTERCARD: re.compile(
        r"^(5[1-5]|222[1-9]|22[3-9]\d|2[3-6]\d{2}|27[01]\d|2720)"
    ),
    CardBrand.AMEX: re.compile(r"^3[47]"),
    CardBrand.DISCOVER: re.compile(r"^(6011|65|64[4-9])"),
}
"""Prefix pattern for each brand. The patterns do not overlap, so the first match wins."""
