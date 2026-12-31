import unittest

from atlas_voyages.utils.pan import normalize_pan


class NormalizePanTests(unittest.TestCase):
    def test_separators_are_stripped(self) -> None:
        self.assertEqual(normalize_pan("4111 1111-1111 1111"), "4111111111111111")

    def test_malformed_input_returns_none(self) -> None:
        cases = {
            "empty": "",
            "letters": "41a1",
            "too short": "4" * 12,
            "too long": "4" * 20,
            "full-width digits": "４１１１１１１１１１１１１１１１",
        }

        for name, value in cases.items():
            with self.subTest(case=name):
                self.assertIsNone(normalize_pan(value))

    def test_boundary_lengths_are_accepted(self) -> None:
        self.assertEqual(normalize_pan("4" * 13), "4" * 13)
        self.assertEqual(normalize_pan("4" * 19), "4" * 19)
