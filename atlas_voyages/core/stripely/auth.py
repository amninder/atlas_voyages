"""API key check."""

from __future__ import annotations

import hmac

from atlas_voyages.constants.stripely import API_KEY_PREFIX

from .errors import AuthenticationError
from .settings import Context

_BEARER = "Bearer "


def authenticate(ctx: Context, authorization: str | None) -> None:
    """Check the ``Authorization: Bearer <key>`` header.

    With ``Settings.api_key`` set, the key must match it exactly. Otherwise any key
    that starts with ``API_KEY_PREFIX`` is accepted.

    Args:
        ctx (Context): Provides the settings.
        authorization (str | None): The raw header value, or ``None`` if it was not sent.

    Raises:
        AuthenticationError: The header is missing, malformed or the key is wrong.

    Example:
        >>> from atlas_voyages.core.stripely.auth import authenticate
        >>> authenticate(stripely_ctx, "Bearer sk_test_playground")
        >>> authenticate(stripely_ctx, "Bearer sk_test_wrong")
        Traceback (most recent call last):
            ...
        atlas_voyages.core.stripely.errors.AuthenticationError: ...
    """
    if not authorization or not authorization.startswith(_BEARER):
        raise AuthenticationError(
            "No API key provided. Send it as 'Authorization: Bearer <key>'."
        )

    key = authorization[len(_BEARER) :].strip()
    expected = ctx.settings.api_key

    if expected is not None:
        valid = hmac.compare_digest(key.encode(), expected.encode())
    else:
        valid = key.startswith(API_KEY_PREFIX) and len(key) > len(API_KEY_PREFIX)

    if not valid:
        raise AuthenticationError("Invalid API key provided.")
