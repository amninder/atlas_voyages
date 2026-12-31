"""API key check for the gateway."""

from __future__ import annotations

import hmac

from .errors import AuthenticationRequired
from .settings import Context

_BEARER = "Bearer "


def authenticate(ctx: Context, authorization: str | None) -> None:
    """Check the ``Authorization: Bearer <key>`` header.

    The comparison takes the same time whether the key is nearly right or all wrong.

    Args:
        ctx: Provides the configured key.
        authorization: The raw header value, or ``None`` if it was not sent.

    Raises:
        AuthenticationRequired: The header is missing, malformed or the key is wrong.
    """
    if not authorization or not authorization.startswith(_BEARER):
        raise AuthenticationRequired("Send the API key as 'Authorization: Bearer <key>'.")

    key = authorization[len(_BEARER) :].strip()

    if not hmac.compare_digest(key.encode(), ctx.settings.api_key.encode()):
        raise AuthenticationRequired("Invalid API key.")
