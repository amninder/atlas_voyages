import unittest

from atlas_voyages.constants.cards import CardBrand
from atlas_voyages.utils.luhn import detect_brand, luhn_valid

VISA = "4111111111111111"
MASTERCARD = "5555555555554444"
MASTERCARD_2_SERIES = "2223003122003222"
AMEX = "378282246310005"
DISCOVER = "6011111111111117"
ALL = [VISA, MASTERCARD, MASTERCARD_2_SERIES, AMEX, DISCOVER]


class LuhnValidTests(unittest.TestCase):
    def test_test_numbers_are_valid(self) -> None:
        for pan in ALL:
            with self.subTest(pan=pan):
                self.assertTrue(luhn_valid(pan))

    def test_wrong_check_digit_is_invalid(self) -> None:
        for pan in ALL:
            with self.subTest(pan=pan):
                self.assertFalse(luhn_valid(pan[:-1] + str((int(pan[-1]) + 1) % 10)))

    def test_separators_are_ignored(self) -> None:
        for pan in ["4111 1111 1111 1111", "4111-1111-1111-1111", "3782 822463 10005"]:
            with self.subTest(pan=pan):
                self.assertTrue(luhn_valid(pan))

    def test_malformed_input_is_invalid(self) -> None:
        for pan in ["", "abcdefghijklm", "4111a11111111111", "4" * 12, "4" * 20, "４" * 16]:
            with self.subTest(pan=pan):
                self.assertFalse(luhn_valid(pan))

    def test_sandbox_hang_card_fails_luhn(self) -> None:
        self.assertFalse(luhn_valid("4000000000005900"))


class DetectBrandTests(unittest.TestCase):
    def test_brands(self) -> None:
        cases = [
            (VISA, CardBrand.VISA),
            (MASTERCARD, CardBrand.MASTERCARD),
            (MASTERCARD_2_SERIES, CardBrand.MASTERCARD),
            (AMEX, CardBrand.AMEX),
            (DISCOVER, CardBrand.DISCOVER),
            ("6500000000000001", CardBrand.DISCOVER),
            ("6440000000000000", CardBrand.DISCOVER),
            ("2720999999999999", CardBrand.MASTERCARD),
            ("2221000000000000", CardBrand.MASTERCARD),
            ("4111 1111 1111 1111", CardBrand.VISA),
        ]

        for pan, brand in cases:
            with self.subTest(pan=pan):
                self.assertIs(detect_brand(pan), brand)

    def test_unknown_or_malformed_is_none(self) -> None:
        for pan in ["9111111111111111", "2220000000000001", "2721000000000000", "", "abc"]:
            with self.subTest(pan=pan):
                self.assertIsNone(detect_brand(pan))
