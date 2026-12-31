"""Both clients through the common interface, against both mocks running in one process."""

import unittest

from atlas_voyages.integrations import PspClient
from atlas_voyages.integrations.adyenta import AdyentaClient
from atlas_voyages.integrations.stripely import StripelyClient
from atlas_voyages.models.enums import AttemptOutcome as O

from .support import (
    ADYENTA_PASSWORD,
    ADYENTA_URL,
    ADYENTA_USER,
    GOOD,
    HANG,
    INSUFFICIENT,
    STOLEN,
    STRIPELY_KEY,
    STRIPELY_URL,
    SYSTEM_ERROR,
    card,
    start_adyenta,
    start_stripely,
    stop,
)

EXPECTED = {
    GOOD: O.SUCCEEDED,
    INSUFFICIENT: O.SOFT_DECLINE,
    STOLEN: O.HARD_DECLINE,
    SYSTEM_ERROR: O.UNKNOWN,
    HANG: O.UNKNOWN,
}
"""The same five cards give the same common outcome at both vendors."""


class BothVendorsTests(unittest.TestCase):
    """The gateway can treat the two vendors alike."""

    def setUp(self) -> None:
        """Start both mocks at once and build one client for each."""
        stripely_server, adyenta_server = start_stripely(), start_adyenta()
        self.addCleanup(stop, stripely_server)
        self.addCleanup(stop, adyenta_server)
        self.clients: dict[str, PspClient] = {
            "stripely": StripelyClient(STRIPELY_URL, STRIPELY_KEY, http=stripely_server),
            "adyenta": AdyentaClient(ADYENTA_URL, ADYENTA_USER, ADYENTA_PASSWORD, http=adyenta_server),
        }
        self.currency = {"stripely": "usd", "adyenta": "USD"}

    def test_same_card_same_outcome_at_both_vendors(self) -> None:
        """Every sandbox card ends the same way whichever vendor is asked."""
        for code, client in self.clients.items():
            for number, outcome in EXPECTED.items():
                with self.subTest(vendor=code, number=number):
                    token = client.tokenize(card(number))
                    self.assertTrue(token.succeeded, token)

                    result = client.charge(
                        token=token.token, amount_minor=1050, currency=self.currency[code],
                        reference="BKG-1", idempotency_key=f"{code}-{number}",
                    )  # fmt: skip

                    self.assertEqual(result.outcome, outcome)

    def test_tokens_only_work_at_their_own_vendor(self) -> None:
        """A token from one vendor is an invalid request at the other, so fallback needs a token each."""
        tokens = {code: client.tokenize(card()).token for code, client in self.clients.items()}

        for code, client in self.clients.items():
            other = next(token for name, token in tokens.items() if name != code)
            result = client.charge(
                token=other, amount_minor=100, currency=self.currency[code], reference="r", idempotency_key="k"
            )

            with self.subTest(vendor=code):
                self.assertEqual(result.outcome, O.INVALID_REQUEST)

    def test_charge_then_refund_everywhere(self) -> None:
        """The same call sequence works at both vendors."""
        for code, client in self.clients.items():
            with self.subTest(vendor=code):
                token = client.tokenize(card()).token
                charge = client.charge(
                    token=token, amount_minor=1050, currency=self.currency[code], reference="r", idempotency_key="k1"
                )
                refund = client.refund(transaction_id=charge.transaction_id, amount_minor=1050, currency=self.currency[code])

                self.assertTrue(charge.succeeded and refund.succeeded)
                self.assertNotEqual(charge.transaction_id, refund.refund_id)

    def test_only_stripely_can_replay_a_charge(self) -> None:
        """The gateway reads this flag to know whether an unknown charge may be sent again."""
        self.assertEqual({c: v.idempotent_charges for c, v in self.clients.items()}, {"stripely": True, "adyenta": False})
