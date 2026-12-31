"""Tests for ``atlas_voyages.core.stripely.tokens``."""

import sqlalchemy as sa

from atlas_voyages.constants.stripely import TEST_CARDS, CardBehavior
from atlas_voyages.core.stripely import tokens
from atlas_voyages.core.stripely.errors import InvalidRequestError
from atlas_voyages.models.core import db_session
from atlas_voyages.models.stripely import StripelyToken
from atlas_voyages.utils.crypto import DecryptionError, decrypt, fingerprint

from .support import GOOD_CARD, StripelyTestCase


class CreateTokenTests(StripelyTestCase):
    """Tests for :func:`atlas_voyages.core.stripely.tokens.create_token`."""

    def create(self, **overrides):
        """Create a token with default card values."""
        args = {"number": GOOD_CARD, "exp_month": 8, "exp_year": 2029, "cvc": "123"}
        args.update(overrides)
        return tokens.create_token(self.ctx, **args)

    def test_response_shape(self) -> None:
        """The answer has the contract's fields and no card number."""
        token = self.create(number="4242 4242 4242 4242")

        self.assertEqual(set(token), {"id", "object", "brand", "last4", "created"})
        self.assertTrue(token["id"].startswith("tok_st_"))
        self.assertEqual(len(token["id"]), len("tok_st_") + 16)
        self.assertEqual((token["object"], token["brand"], token["last4"]), ("token", "visa", "4242"))
        self.assertEqual(token["created"], self.now[0])

    def test_brand_detection(self) -> None:
        """The brand comes from the card prefix, and unknown prefixes are ``unknown``."""
        for number, brand in [
            ("5555555555554444", "mastercard"),
            ("378282246310005", "amex"),
            ("9111111111111110", "unknown"),
        ]:
            with self.subTest(number=number):
                self.assertEqual(self.create(number=number)["brand"], brand)

    def test_number_is_stored_encrypted_and_bound_to_the_token(self) -> None:
        """The stored number decrypts only with the key and its own token id."""
        token_id = self.create()["id"]
        row = db_session.get(StripelyToken, token_id)

        self.assertNotIn(GOOD_CARD.encode(), row.pan_ciphertext)
        self.assertEqual(
            decrypt(self.ctx.settings.encryption_key, row.pan_nonce, row.pan_ciphertext, token_id.encode()),
            GOOD_CARD.encode(),
        )

        with self.assertRaises(DecryptionError):
            decrypt(self.ctx.settings.encryption_key, row.pan_nonce, row.pan_ciphertext, b"tok_st_other")

        self.assertEqual(row.fingerprint, fingerprint(self.ctx.settings.fingerprint_secret, GOOD_CARD))
        db_session.remove()

    def test_cvc_and_number_are_not_columns(self) -> None:
        """There is no column for a CVC or a plain card number."""
        names = set(StripelyToken.__table__.c.keys())

        self.assertFalse({"cvc", "number", "pan"} & names)

    def test_test_cards_set_the_behavior(self) -> None:
        """Each sandbox test card gets its behaviour and any other card succeeds."""
        cases = {
            "4242424242424242": CardBehavior.SUCCEED,
            "4000000000009995": CardBehavior.INSUFFICIENT_FUNDS,
            "4000000000009979": CardBehavior.STOLEN_CARD,
            "4000000000000119": CardBehavior.API_ERROR,
            "4000000000005900": CardBehavior.HANG,
            "5555555555554444": CardBehavior.SUCCEED,
        }

        for number, behavior in cases.items():
            with self.subTest(number=number):
                token_id = self.create(number=number)["id"]
                self.assertIs(db_session.get(StripelyToken, token_id).behavior, behavior)
                db_session.remove()

    def test_malformed_requests_are_refused_without_echoing_the_card(self) -> None:
        """Bad numbers, codes, months and expired cards raise ``InvalidRequestError``."""
        cases = {
            "letters": {"number": "4242abcd42424242"},
            "too short": {"number": "4" * 12},
            "too long": {"number": "4" * 20},
            "bad checksum": {"number": "4242424242424241"},
            "empty cvc": {"cvc": ""},
            "month 0": {"exp_month": 0},
            "month 13": {"exp_month": 13},
            "expired month": {"exp_year": 2026, "exp_month": 7},
            "expired year": {"exp_year": 2025},
        }

        for name, overrides in cases.items():
            with self.subTest(case=name), self.assertRaises(InvalidRequestError) as caught:
                self.create(**overrides)

            self.assertNotIn("4242", caught.exception.message)

        self.assertEqual(db_session.scalar(sa.select(sa.func.count()).select_from(StripelyToken)), 0)
        db_session.remove()

    def test_luhn_is_enforced_except_for_sandbox_test_cards(self) -> None:
        """A bad checksum is refused, but the listed test cards (even the non-Luhn one) work."""
        with self.assertRaises(InvalidRequestError):
            self.create(number="4242424242424241")

        for number in TEST_CARDS:
            with self.subTest(number=number):
                self.assertTrue(self.create(number=number)["id"].startswith("tok_st_"))

    def test_current_month_is_not_expired(self) -> None:
        """A card that expires this month still works."""
        self.assertEqual(self.create(exp_year=2026, exp_month=8)["last4"], "4242")

    def test_each_call_makes_a_new_reusable_token(self) -> None:
        """The same card gives two different tokens with one fingerprint."""
        first, second = self.create()["id"], self.create()["id"]

        self.assertNotEqual(first, second)
        self.assertEqual(
            db_session.get(StripelyToken, first).fingerprint,
            db_session.get(StripelyToken, second).fingerprint,
        )
        db_session.remove()
