"""Random ids: card tokens such as ``ADYC-8841-2296-0034`` and 16-digit references."""

import secrets

from atlas_voyages.constants.adyenta import PSP_REFERENCE_DIGITS, TOKEN_PREFIX


def new_card_token() -> str:
    """Return a new card token, ``ADYC-`` and three groups of four digits.

    Returns:
        str: A new random token alias.
    """
    groups = (f"{secrets.randbelow(10_000):04d}" for _ in range(3))
    return TOKEN_PREFIX + "-".join(groups)


def new_psp_reference() -> str:
    """Return a new ``pspReference``, 16 random digits.

    Returns:
        str: A new 16-digit reference.

    Example:
        >>> from atlas_voyages.core.adyenta.ids import new_psp_reference
        >>> len(new_psp_reference())
        16
    """
    return f"{secrets.randbelow(10**PSP_REFERENCE_DIGITS):0{PSP_REFERENCE_DIGITS}d}"
