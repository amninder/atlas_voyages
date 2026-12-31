"""Build the vendor clients the gateway uses."""

from __future__ import annotations

import collections.abc as cabc
import os

import httpx

from .adyenta import AdyentaClient
from .errors import ConfigurationError
from .stripely import StripelyClient
from .types import PspClient

BUILDERS = {
    "stripely": StripelyClient.from_env,
    "adyenta": AdyentaClient.from_env,
}
"""Vendor code to the function that builds its client from the environment."""


def build_clients(
    codes: cabc.Iterable[str] | None = None,
    environ: cabc.Mapping[str, str] | None = None,
    *,
    http: httpx.Client | None = None,
) -> dict[str, PspClient]:
    """Build one client per vendor code.

    Args:
        codes (Iterable[str] | None): The vendors to build. Defaults to every known vendor.
        environ (Mapping[str, str] | None): The variables to read. Defaults to ``os.environ``.
        http (httpx.Client | None): One HTTP client shared by all of them, for tests.

    Returns:
        dict[str, PspClient]: Vendor code to client.

    Raises:
        ConfigurationError: A code is unknown, or a vendor's settings are missing.

    Example:
        >>> from atlas_voyages.integrations import build_clients
        >>> clients = build_clients(["stripely"], {"STRIPELY_API_KEY": "sk_test_demo"})
        >>> sorted(clients), clients["stripely"].idempotent_charges
        (['stripely'], True)
    """
    env = os.environ if environ is None else environ
    clients: dict[str, PspClient] = {}

    for code in BUILDERS if codes is None else codes:
        try:
            builder = BUILDERS[code]
        except KeyError:
            raise ConfigurationError(f"Unknown PSP code {code!r}.") from None

        clients[code] = builder(env, http=http)

    return clients
