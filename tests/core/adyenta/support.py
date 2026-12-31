"""Shared test case for the Adyenta sandbox services."""

import typing as t
import unittest

from atlas_voyages.core.adyenta import service
from atlas_voyages.core.adyenta.auth import Credentials
from atlas_voyages.core.adyenta.database import dispose_database, init_database
from atlas_voyages.core.adyenta.settings import Context, Settings

NOW = 1786372290
"""A fixed clock: 2026-08-10."""

GOOD_CARD = "4242424242424242"
CREDENTIALS = Credentials("AtlasVoyages_TEST", "sandbox-secret")


def amount(value: str = "10.50", currency: str = "EUR") -> dict[str, str]:
    """Return an ``amount`` element as a dict."""
    return {"value": value, "currency": currency}


class AdyentaTestCase(unittest.TestCase):
    """Starts an in-memory sandbox database, a fixed clock, a fake sleep and no latency.

    Attributes:
        now: A one-item list holding the current Unix time. Change ``now[0]`` to move time.
        sleeps: Every duration the code asked to sleep.
        ctx: The context to pass to the services.
    """

    latency_ms = (0, 0)

    def setUp(self) -> None:
        """Create the database and the context."""
        self.now = [NOW]
        self.sleeps: list[float] = []
        settings = Settings(hang_seconds=30.0, latency_ms=self.latency_ms)
        self.ctx = Context(
            settings,
            now=lambda: self.now[0],
            sleep=self.sleeps.append,
            uniform=lambda low, high: (low + high) / 2,
        )
        init_database(settings)
        self.addCleanup(dispose_database)

    def run_op(self, operation: str, fields: dict[str, t.Any]) -> dict[str, str]:
        """Run an operation with the sandbox credentials."""
        return service.handle(self.ctx, operation, CREDENTIALS, fields)

    def token(self, number: str = GOOD_CARD) -> str:
        """Tokenize a card and return the ``ADYC-...`` token."""
        return self.run_op(
            "CreateCardToken",
            {
                "merchantAccount": "AtlasVoyages",
                "card": {"number": number, "expiryMonth": "08", "expiryYear": "2029", "cvc": "123"},
            },
        )["cardToken"]

    def charge_fields(self, token: str, **overrides: t.Any) -> dict[str, t.Any]:
        """Return ``AuthoriseAndCapture`` fields with default values."""
        fields: dict[str, t.Any] = {
            "merchantAccount": "AtlasVoyages",
            "merchantReference": "BKG-448291",
            "amount": amount(),
            "cardToken": token,
        }
        fields.update(overrides)
        return fields

    def charge(self, token: str, **overrides: t.Any) -> dict[str, str]:
        """Charge a token with default values."""
        return self.run_op("AuthoriseAndCapture", self.charge_fields(token, **overrides))

    def refund(self, reference: str, value: str = "10.50", currency: str = "EUR") -> dict[str, str]:
        """Refund a charge."""
        return self.run_op(
            "RefundTransaction",
            {
                "merchantAccount": "AtlasVoyages",
                "originalPspReference": reference,
                "amount": amount(value, currency),
            },
        )
