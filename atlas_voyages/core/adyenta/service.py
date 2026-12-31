"""The entry point of the Adyenta sandbox: one call per SOAP operation.

Every call first waits for the sandbox latency, then checks the credentials, then runs
the operation. The API layer only parses the SOAP envelope and calls :func:`handle`.
"""

from __future__ import annotations

import collections.abc as cabc

from .auth import Credentials, authenticate
from .errors import ValidationFault
from .settings import Context
from .tokens import create_card_token
from .transactions import (
    authorise_and_capture,
    get_transaction_status,
    refund_transaction,
)

Fields = dict[str, object]


def _create_card_token(ctx: Context, fields: Fields) -> dict[str, str]:
    """Run ``CreateCardToken`` from its request fields."""
    card = fields.get("card")
    return create_card_token(
        ctx,
        merchant_account=str(fields.get("merchantAccount") or ""),
        card=card if isinstance(card, dict) else {},
    )


OPERATIONS: dict[str, cabc.Callable[[Context, Fields], dict[str, str]]] = {
    "CreateCardToken": _create_card_token,
    "AuthoriseAndCapture": authorise_and_capture,
    "RefundTransaction": refund_transaction,
    "GetTransactionStatus": get_transaction_status,
}
"""Operation name to the function that runs it."""


def simulate_latency(ctx: Context) -> None:
    """Sleep for a random time in the configured latency range, if there is one.

    Args:
        ctx (Context): The sandbox context, which holds the delay range and the sleep function.

    Example:
        >>> from atlas_voyages.core.adyenta.service import simulate_latency
        >>> simulate_latency(adyenta_ctx)
    """
    low, high = ctx.settings.latency_ms

    if high > 0:
        ctx.sleep(ctx.uniform(low, high) / 1000)


def handle(
    ctx: Context, operation: str, credentials: Credentials | None, fields: Fields
) -> dict[str, str]:
    """Run one SOAP operation.

    Args:
        ctx (Context): The settings, clock and sleep.
        operation (str): The operation name, such as ``"AuthoriseAndCapture"``.
        credentials (Credentials | None): From the ``Security`` header, or ``None`` if it was
            missing.
        fields (Fields): The request element as a dict.

    Returns:
        dict[str, str]: The fields of the response element, in WSDL order.

    Raises:
        AuthenticationFault: Bad or missing credentials.
        ValidationFault: Unknown operation or a bad request.
        InternalFault: The simulated card failed.

    Example:
        >>> from atlas_voyages.core.adyenta.auth import Credentials
        >>> from atlas_voyages.core.adyenta.service import handle
        >>> credentials = Credentials("AtlasVoyages_TEST", "sandbox-secret")
        >>> card = {"number": "4242424242424242", "expiryMonth": "8", "expiryYear": "2029", "cvc": "123"}
        >>> answer = handle(adyenta_ctx, "CreateCardToken", credentials,
        ...                 {"merchantAccount": "AtlasVoyages", "card": card})
        >>> answer["cardToken"].startswith("ADYC-")
        True
        >>> handle(adyenta_ctx, "NoSuchOperation", credentials, {})
        Traceback (most recent call last):
            ...
        atlas_voyages.core.adyenta.errors.ValidationFault: ...
    """
    simulate_latency(ctx)
    authenticate(ctx, credentials)

    try:
        run = OPERATIONS[operation]
    except KeyError:
        raise ValidationFault(f"unknown operation {operation!r}.") from None

    return run(ctx, fields)
