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
    return {"value": value, "currency": currency}


class AdyentaTestCase(unittest.TestCase):
    latency_ms = (0, 0)

    def setUp(self) -> None:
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
        return service.handle(self.ctx, operation, CREDENTIALS, fields)

    def token(self, number: str = GOOD_CARD) -> str:
        return self.run_op(
            "CreateCardToken",
            {
                "merchantAccount": "AtlasVoyages",
                "card": {"number": number, "expiryMonth": "08", "expiryYear": "2029", "cvc": "123"},
            },
        )["cardToken"]

    def charge_fields(self, token: str, **overrides: t.Any) -> dict[str, t.Any]:
        fields: dict[str, t.Any] = {
            "merchantAccount": "AtlasVoyages",
            "merchantReference": "BKG-448291",
            "amount": amount(),
            "cardToken": token,
        }
        fields.update(overrides)
        return fields

    def charge(self, token: str, **overrides: t.Any) -> dict[str, str]:
        return self.run_op("AuthoriseAndCapture", self.charge_fields(token, **overrides))

    def refund(self, reference: str, value: str = "10.50", currency: str = "EUR") -> dict[str, str]:
        return self.run_op(
            "RefundTransaction",
            {
                "merchantAccount": "AtlasVoyages",
                "originalPspReference": reference,
                "amount": amount(value, currency),
            },
        )
