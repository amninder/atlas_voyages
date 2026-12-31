"""Shared HTTP helpers for the vendor clients."""

from __future__ import annotations

import typing as t

import httpx

from atlas_voyages.models.enums import AttemptOutcome

from .errors import TransportFailure

DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=2.0)
"""Connect in 2 s and wait at most 10 s for an answer.

It is shorter than the 30 s the sandbox hang card stays silent, so a hanging vendor
is cut off and reported as ``UNKNOWN`` instead of blocking the gateway.
"""

MAX_MESSAGE_LENGTH = 200
"""Vendor text is cut to this length before it is kept."""


def clip(text: object) -> str | None:
    """Return vendor text cut to a safe length, or ``None`` if it is not text.

    Args:
        text: A message from a vendor answer.

    Returns:
        The text, at most ``MAX_MESSAGE_LENGTH`` characters, or ``None``.
    """
    return text[:MAX_MESSAGE_LENGTH] if isinstance(text, str) and text else None


def send(client: httpx.Client, method: str, url: str, **kwargs: t.Any) -> httpx.Response:
    """Send a request and turn network failures into :class:`TransportFailure`.

    Failing to connect, or to get a connection from the pool, means the vendor never
    saw the request (``UNAVAILABLE``). Any other failure (a timeout while waiting, a
    dropped connection) may have happened after the vendor started work, so it is
    ``UNKNOWN``. The messages name the kind of failure and never include the request.

    Args:
        client: The HTTP client.
        method: ``"GET"`` or ``"POST"``.
        url: The full URL.
        **kwargs: Passed to :meth:`httpx.Client.request`.

    Returns:
        The response, whatever its status.

    Raises:
        TransportFailure: The call did not produce a response.
    """
    try:
        return client.request(method, url, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
        raise TransportFailure(
            AttemptOutcome.UNAVAILABLE, f"could not connect ({type(error).__name__})"
        ) from None
    except httpx.TimeoutException as error:
        raise TransportFailure(
            AttemptOutcome.UNKNOWN, f"no answer in time ({type(error).__name__})"
        ) from None
    except httpx.TransportError as error:
        raise TransportFailure(
            AttemptOutcome.UNKNOWN, f"connection failed ({type(error).__name__})"
        ) from None
