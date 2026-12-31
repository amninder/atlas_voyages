"""Shared test case for the Stripely sandbox services."""

import typing as t
import unittest

from atlas_voyages.core.stripely import charges, tokens
from atlas_voyages.core.stripely.database import dispose_database, init_database
from atlas_voyages.core.stripely.settings import Context, Settings

NOW = 1786372290
"""A fixed clock: 2026-08-10."""

GOOD_CARD = "4242424242424242"


class StripelyTestCase(unittest.TestCase):
    """Starts an in-memory sandbox database, a fixed clock and a fake sleep.

    Attributes:
        now: A one-item list holding the current Unix time. Change ``now[0]`` to move time.
        sleeps: Every duration the code asked to sleep.
        ctx: The context to pass to the services.
    """

    def setUp(self) -> None:
        """Create the database and the context."""
        self.now = [NOW]
        self.sleeps: list[float] = []
        settings = Settings(hang_seconds=30.0)
        self.ctx = Context(settings, now=lambda: self.now[0], sleep=self.sleeps.append)
        init_database(settings)
        self.addCleanup(dispose_database)

    def token(self, number: str = GOOD_CARD) -> str:
        """Tokenize a card and return the token id.

        Args:
            number: The card number.

        Returns:
            The ``tok_st_...`` id.
        """
        return tokens.create_token(
            self.ctx, number=number, exp_month=8, exp_year=2029, cvc="123"
        )["id"]

    def charge(self, source: str, **overrides: t.Any) -> charges.Reply:
        """Charge a token with default values.

        Args:
            source: The token id.
            **overrides: Replace any argument of ``create_charge``.

        Returns:
            The reply of :func:`~atlas_voyages.core.stripely.charges.create_charge`.
        """
        args: dict[str, t.Any] = {
            "amount": 1050,
            "currency": "usd",
            "source": source,
            "reference": "BKG-448291",
        }
        args.update(overrides)
        return charges.create_charge(self.ctx, **args)
