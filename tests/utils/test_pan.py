"""Tests for ``atlas_voyages.utils.pan``."""

import unittest

from atlas_voyages.utils.pan import normalize_pan


class NormalizePanTests(unittest.TestCase):
    """Tests for :func:`atlas_voyages.utils.pan.normalize_pan`."""

    def test_separators_are_stripped(self) -> None:
        """Spaces and dashes are removed."""
        self.assertEqual(normalize_pan("4111 1111-1111 1111"), "4111111111111111")

    def test_malformed_input_returns_none(self) -> None:
        """Anything that is not 13 to 19 ASCII digits gives ``None``."""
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
        """Exactly 13 and exactly 19 digits are fine."""
        self.assertEqual(normalize_pan("4" * 13), "4" * 13)
        self.assertEqual(normalize_pan("4" * 19), "4" * 19)
