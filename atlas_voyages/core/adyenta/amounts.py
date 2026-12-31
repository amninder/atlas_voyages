"""Amounts: decimal strings in major units on the wire, integer minor units inside."""

from __future__ import annotations

import re

from atlas_voyages.constants.adyenta import SUPPORTED_CURRENCIES

from .errors import ValidationFault

_AMOUNT = re.compile(r"\d{1,12}(\.\d{1,2})?")


def parse_amount(value: object, currency: object) -> tuple[int, str]:
    """Validate an ``amount`` and convert it to minor units.

    Args:
        value (object): The ``value`` element, a decimal string such as ``"10.50"``.
        currency (object): The ``currency`` element, ``"USD"`` or ``"EUR"``.

    Returns:
        tuple[int, str]: ``(minor_units, currency)``, for example ``(1050, "EUR")``.

    Raises:
        ValidationFault: The currency is unsupported, or the value is not a positive decimal with at
            most two decimals.

    Example:
        >>> from atlas_voyages.core.adyenta.amounts import parse_amount
        >>> parse_amount("10.50", "USD")
        (1050, 'USD')
    """
    if currency not in SUPPORTED_CURRENCIES:
        supported = ", ".join(sorted(SUPPORTED_CURRENCIES))
        raise ValidationFault(f"unsupported currency. Supported: {supported}.")

    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise ValidationFault("malformed amount. Use a decimal string such as '10.50'.")

    whole, _, fraction = value.partition(".")
    minor = int(whole) * 100 + int(fraction.ljust(2, "0") or 0)

    if minor < 1:
        raise ValidationFault("amount must be greater than zero.")

    return minor, str(currency)


def format_amount(minor: int) -> str:
    """Write minor units as a major-unit decimal string.

    Args:
        minor (int): Amount in cents.

    Returns:
        str: For example ``"10.50"``.

    Example:
        >>> from atlas_voyages.core.adyenta.amounts import format_amount
        >>> format_amount(1050), format_amount(5)
        ('10.50', '0.05')
    """
    return f"{minor // 100}.{minor % 100:02d}"
