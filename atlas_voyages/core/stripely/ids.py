"""Random ids such as ``tok_st_8Ge2xQb4kR9mVw1c``."""

import secrets
import string

from atlas_voyages.constants.stripely import ID_RANDOM_LENGTH

_ALPHABET = string.ascii_letters + string.digits


def new_id(prefix: str) -> str:
    """Return ``prefix`` followed by ``ID_RANDOM_LENGTH`` random letters and digits.

    Args:
        prefix (str): The id prefix, for example ``TOKEN_PREFIX``.

    Returns:
        str: A new id. It comes from ``secrets``, so it cannot be guessed.

    Example:
        >>> from atlas_voyages.core.stripely.ids import new_id
        >>> new_id("ch_").startswith("ch_")
        True
    """
    return prefix + "".join(secrets.choice(_ALPHABET) for _ in range(ID_RANDOM_LENGTH))
