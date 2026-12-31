"""Tests for ``atlas_voyages.core.adyenta.tokens``."""

import re

from atlas_voyages.constants.sandbox import TEST_CARDS, CardBehavior
from atlas_voyages.core.adyenta.errors import ValidationFault
from atlas_voyages.models.adyenta import AdyentaToken
from atlas_voyages.models.core import db_session
from atlas_voyages.utils.crypto import decrypt

from .support import GOOD_CARD, AdyentaTestCase


class CreateCardTokenTests(AdyentaTestCase):
    """``CreateCardToken``."""

    def card(self, **overrides: str) -> dict:
        """Return a ``CreateCardToken`` request with default card values."""
        card = {"number": GOOD_CARD, "expiryMonth": "08", "expiryYear": "2029", "cvc": "123", **overrides}
        return {"merchantAccount": "AtlasVoyages", "card": card}

    def test_token_format_and_response(self) -> None:
        """The answer is just ``cardToken``, shaped ``ADYC-dddd-dddd-dddd``."""
        result = self.run_op("CreateCardToken", self.card())

        self.assertEqual(list(result), ["cardToken"])
        self.assertRegex(result["cardToken"], r"^ADYC-\d{4}-\d{4}-\d{4}$")

    def test_number_is_stored_encrypted_and_bound_to_the_token(self) -> None:
        """The stored number decrypts only with the key and its own token."""
        token = self.token()
        row = db_session.get(AdyentaToken, token)

        self.assertNotIn(GOOD_CARD.encode(), row.pan_ciphertext)
        self.assertEqual(
            decrypt(self.ctx.settings.encryption_key, row.pan_nonce, row.pan_ciphertext, token.encode()),
            GOOD_CARD.encode(),
        )
        self.assertNotIn("cvc", AdyentaToken.__table__.c)
        db_session.remove()

    def test_test_cards_set_the_behavior(self) -> None:
        """Each sandbox test card gets its behaviour, other cards succeed."""
        for number, behavior in {**TEST_CARDS, "5555555555554444": CardBehavior.SUCCEED}.items():
            with self.subTest(number=number):
                token = self.token(number)
                self.assertIs(db_session.get(AdyentaToken, token).behavior, behavior)
                db_session.remove()

    def test_malformed_cards_are_refused_without_echoing_them(self) -> None:
        """Bad numbers, checksums, months, years and codes give fault ``[702]``."""
        cases = {
            "letters": {"number": "4242abcd42424242"},
            "short": {"number": "4" * 12},
            "bad checksum": {"number": "4242424242424241"},
            "month 13": {"expiryMonth": "13"},
            "month letters": {"expiryMonth": "ab"},
            "expired": {"expiryYear": "2025"},
            "expired this year": {"expiryMonth": "07", "expiryYear": "2026"},
            "no cvc": {"cvc": ""},
        }

        for name, overrides in cases.items():
            with self.subTest(case=name), self.assertRaises(ValidationFault) as caught:
                self.run_op("CreateCardToken", self.card(**overrides))

            self.assertEqual(caught.exception.code, "702")
            self.assertNotIn("4242", caught.exception.message)

    def test_missing_fields(self) -> None:
        """A missing account, card or field is a fault."""
        for fields in [{"card": self.card()["card"]}, {"merchantAccount": "A"}, self.card(number="")]:
            with self.subTest(fields=list(fields)), self.assertRaises(ValidationFault):
                self.run_op("CreateCardToken", fields)

    def test_tokens_are_reusable_and_unique(self) -> None:
        """The same card gives different tokens with one fingerprint."""
        first, second = self.token(), self.token()

        self.assertNotEqual(first, second)
        self.assertEqual(
            db_session.get(AdyentaToken, first).fingerprint, db_session.get(AdyentaToken, second).fingerprint
        )
        self.assertTrue(re.fullmatch(r"ADYC-\d{4}-\d{4}-\d{4}", first))
        db_session.remove()
