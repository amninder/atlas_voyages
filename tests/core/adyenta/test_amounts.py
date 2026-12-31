"""Tests for ``atlas_voyages.core.adyenta.amounts``."""

import unittest

from atlas_voyages.core.adyenta.amounts import format_amount, parse_amount
from atlas_voyages.core.adyenta.errors import ValidationFault


class AmountTests(unittest.TestCase):
    """Parsing and formatting amounts."""

    def test_parse(self) -> None:
        """Major-unit strings become minor units."""
        cases = {"10.50": 1050, "10.5": 1050, "10": 1000, "0.01": 1, "0.99": 99, "123456.78": 12345678}

        for text, minor in cases.items():
            with self.subTest(value=text):
                self.assertEqual(parse_amount(text, "EUR"), (minor, "EUR"))

    def test_malformed_values_are_refused(self) -> None:
        """Anything but a positive decimal with at most two decimals is a fault."""
        for value in ["", "abc", "-1.00", "1.234", "1,50", "0", "0.00", " ", None, 10.5, "1e3", "10."]:
            with self.subTest(value=value), self.assertRaises(ValidationFault):
                parse_amount(value, "USD")

    def test_currencies(self) -> None:
        """Only uppercase USD and EUR are accepted."""
        for currency in ["USD", "EUR"]:
            parse_amount("1.00", currency)

        for currency in ["usd", "GBP", "", None]:
            with self.subTest(currency=currency), self.assertRaises(ValidationFault):
                parse_amount("1.00", currency)

    def test_format(self) -> None:
        """Minor units are written with two decimals."""
        self.assertEqual([format_amount(n) for n in (1050, 5, 100, 12345678)], ["10.50", "0.05", "1.00", "123456.78"])
