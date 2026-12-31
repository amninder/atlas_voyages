import typing as t
import unittest

from atlas_voyages.core.stripely import charges, tokens
from atlas_voyages.core.stripely.database import dispose_database, init_database
from atlas_voyages.core.stripely.settings import Context, Settings

NOW = 1786372290
"""A fixed clock: 2026-08-10."""

GOOD_CARD = "4242424242424242"


class StripelyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.now = [NOW]
        self.sleeps: list[float] = []
        settings = Settings(hang_seconds=30.0)
        self.ctx = Context(settings, now=lambda: self.now[0], sleep=self.sleeps.append)
        init_database(settings)
        self.addCleanup(dispose_database)

    def token(self, number: str = GOOD_CARD) -> str:
        return tokens.create_token(
            self.ctx, number=number, exp_month=8, exp_year=2029, cvc="123"
        )["id"]

    def charge(self, source: str, **overrides: t.Any) -> charges.Reply:
        args: dict[str, t.Any] = {
            "amount": 1050,
            "currency": "usd",
            "source": source,
            "reference": "BKG-448291",
        }
        args.update(overrides)
        return charges.create_charge(self.ctx, **args)
