"""A ready-made gateway to try the code in IPython, with no servers to start.

``start()`` runs the Stripely and Adyenta sandboxes inside this process, wires the gateway
to them, creates the gateway database in memory and saves one test card. Every ``Example``
in the docstrings of this project assumes the names in :meth:`Playground.namespace`.

Example:
    >>> from atlas_voyages.playground import start
    >>> pg = start()
    >>> ctx, method_id = pg.ctx, pg.method_id
    >>> sorted(pg.clients)
    ['adyenta', 'stripely']
    >>> pg.stop()
"""

from __future__ import annotations

import typing as t
import warnings

from atlas_voyages.integrations import CardDetails

GOOD_CARD = "4242424242424242"
"""A sandbox card that always succeeds."""

STRIPELY_URL = "http://testserver/v1"
STRIPELY_KEY = "sk_test_playground"
ADYENTA_URL = "http://testserver/soap/Payment/v12"
ADYENTA_USER = "AtlasVoyages_TEST"
ADYENTA_PASSWORD = "sandbox-secret"


class Playground:
    """The running pieces: two sandboxes, the gateway context and a saved card.

    Attributes:
        ctx (Context): The gateway context. Pass it to every service.
        clients (dict[str, PspClient]): The two PSP clients, by code.
        method_id (int): Id of the saved card ``4242 4242 4242 4242``.
        servers (list[Any]): The in-memory sandbox servers, kept so ``stop`` can close them.
        sandboxes (dict[str, Any]): The sandbox contexts, by PSP code.
    """

    def __init__(
        self,
        ctx: t.Any,
        clients: dict[str, t.Any],
        method_id: int,
        servers: list[t.Any],
        sandboxes: dict[str, t.Any],
    ) -> None:
        """Keep the pieces that ``start`` built.

        Args:
            ctx (Any): The gateway context.
            clients (dict[str, Any]): The PSP clients, by code.
            method_id (int): Id of the saved card.
            servers (list[Any]): The sandbox servers to close on ``stop``.
            sandboxes (dict[str, Any]): The sandbox contexts, by PSP code.
        """
        self.sandboxes = sandboxes
        self.ctx = ctx
        self.clients = clients
        self.method_id = method_id
        self.servers = servers

    def save_card(self, number: str = GOOD_CARD) -> int:
        """Save another test card and return its payment method id.

        Args:
            number (str): A sandbox card number. See ``atlas_voyages.constants.sandbox``.

        Returns:
            int: The new payment method's id.

        Example:
            >>> declined = save_card("4000000000009995")
            >>> declined != method_id
            True
        """
        from atlas_voyages.core.payment_methods.service import create_payment_method

        card = CardDetails(number=number, exp_month=8, exp_year=2029, cvc="123")
        return create_payment_method(self.ctx, card)["id"]

    def namespace(self) -> dict[str, t.Any]:
        """Return the names the docstring examples use.

        Returns:
            dict[str, Any]: ``ctx`` (gateway context), ``clients`` (PSP clients), ``method_id``
                (saved card), ``card`` (its details), ``save_card`` (save another test card),
                ``stripely_ctx`` and ``adyenta_ctx`` (the sandboxes' contexts).

        Example:
            >>> from atlas_voyages.playground import start
            >>> pg = start()
            >>> sorted(pg.namespace())
            ['adyenta_ctx', 'card', 'clients', 'ctx', 'method_id', 'save_card', 'stripely_ctx']
            >>> pg.stop()
        """
        card = CardDetails(number=GOOD_CARD, exp_month=8, exp_year=2029, cvc="123")
        return {
            "ctx": self.ctx,
            "clients": self.clients,
            "method_id": self.method_id,
            "card": card,
            "save_card": self.save_card,
            "stripely_ctx": self.sandboxes["stripely"],
            "adyenta_ctx": self.sandboxes["adyenta"],
        }

    def stop(self) -> None:
        """Stop the sandboxes and close the databases."""
        from atlas_voyages.core.gateway.database import dispose_database

        dispose_database()

        for server in reversed(self.servers):
            server.__exit__(None, None, None)

        self.servers.clear()


def start() -> Playground:
    """Start the sandboxes, the gateway database and one saved card.

    Returns:
        Playground: The running pieces. Call ``stop()`` when done.

    Example:
        >>> from atlas_voyages.playground import start
        >>> pg = start()
        >>> pg.ctx.settings.default_window_seconds
        300
        >>> pg.stop()
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient

    from atlas_voyages.api.adyenta.app import create_app as adyenta_app
    from atlas_voyages.api.stripely.app import create_app as stripely_app
    from atlas_voyages.core.adyenta.settings import Context as AdyentaContext
    from atlas_voyages.core.adyenta.settings import Settings as AdyentaSettings
    from atlas_voyages.core.gateway.database import init_database
    from atlas_voyages.core.gateway.settings import Context, Settings
    from atlas_voyages.core.payment_methods.service import create_payment_method
    from atlas_voyages.core.psp.seed import seed_psps
    from atlas_voyages.core.stripely.settings import Context as StripelyContext
    from atlas_voyages.core.stripely.settings import Settings as StripelySettings
    from atlas_voyages.core.uow import unit_of_work
    from atlas_voyages.integrations.adyenta import AdyentaClient
    from atlas_voyages.integrations.stripely import StripelyClient

    def no_sleep(_: float) -> None:
        """Skip the sandboxes' pretend delays."""

    stripely_ctx = StripelyContext(StripelySettings(api_key=STRIPELY_KEY), sleep=no_sleep)
    adyenta_ctx = AdyentaContext(AdyentaSettings(latency_ms=(0, 0)), sleep=no_sleep)
    stripely = TestClient(stripely_app(stripely_ctx))
    adyenta = TestClient(adyenta_app(adyenta_ctx))
    servers = [stripely, adyenta]

    for server in servers:
        server.__enter__()

    clients = {
        "stripely": StripelyClient(STRIPELY_URL, STRIPELY_KEY, http=stripely),
        "adyenta": AdyentaClient(ADYENTA_URL, ADYENTA_USER, ADYENTA_PASSWORD, http=adyenta),
    }
    ctx = Context(Settings(api_key="playground"), clients)
    init_database(ctx.settings)

    with unit_of_work() as session:
        seed_psps(session)

    card = CardDetails(number=GOOD_CARD, exp_month=8, exp_year=2029, cvc="123")
    sandboxes = {"stripely": stripely_ctx, "adyenta": adyenta_ctx}
    return Playground(ctx, clients, create_payment_method(ctx, card)["id"], servers, sandboxes)
