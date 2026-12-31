"""Credentials check for the SOAP ``Security`` header."""

from __future__ import annotations

import dataclasses
import hmac

from .errors import AuthenticationFault
from .settings import Context


@dataclasses.dataclass(frozen=True)
class Credentials:
    """The user name and password from the ``Security`` header, ``repr`` hides the password.

    Attributes:
        username (str): The username from the SOAP header.
        password (str): The password from the SOAP header.
    """

    username: str
    password: str = dataclasses.field(repr=False)


def authenticate(ctx: Context, credentials: Credentials | None) -> None:
    """Check the credentials of a request.

    Args:
        ctx (Context): Provides the accepted user name and password.
        credentials (Credentials | None): What the request sent, or ``None`` if there was no header.

    Raises:
        AuthenticationFault: The header is missing or the credentials are wrong.

    Example:
        >>> from atlas_voyages.core.adyenta.auth import Credentials, authenticate
        >>> authenticate(adyenta_ctx, Credentials("AtlasVoyages_TEST", "sandbox-secret"))
        >>> authenticate(adyenta_ctx, None)
        Traceback (most recent call last):
            ...
        atlas_voyages.core.adyenta.errors.AuthenticationFault: ...
    """
    if credentials is None:
        raise AuthenticationFault("Security header is missing.")

    user_ok = hmac.compare_digest(credentials.username.encode(), ctx.settings.username.encode())
    password_ok = hmac.compare_digest(credentials.password.encode(), ctx.settings.password.encode())

    if not (user_ok and password_ok):
        raise AuthenticationFault()
