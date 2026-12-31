"""Tests for ``atlas_voyages.core.stripely.refunds``."""

import sqlalchemy as sa

from atlas_voyages.core.stripely import refunds
from atlas_voyages.core.stripely.errors import InvalidRequestError
from atlas_voyages.models.core import db_session
from atlas_voyages.models.stripely import StripelyRefund

from .support import NOW, StripelyTestCase


class CreateRefundTests(StripelyTestCase):
    """Tests for :func:`atlas_voyages.core.stripely.refunds.create_refund`."""

    def setUp(self) -> None:
        """Make a charge of 1050."""
        super().setUp()
        self.charge_id = self.charge(self.token()).body["id"]

    def refund(self, amount: int | None = None) -> dict:
        """Refund the charge."""
        return refunds.create_refund(self.ctx, charge_id=self.charge_id, amount=amount)

    def test_full_refund_when_amount_omitted(self) -> None:
        """No amount refunds the whole charge."""
        result = self.refund()

        self.assertTrue(result.pop("id").startswith("re_"))
        self.assertEqual(
            result,
            {"object": "refund", "charge": self.charge_id, "status": "succeeded", "amount": 1050, "created": NOW},
        )

    def test_partial_refunds_add_up(self) -> None:
        """Partial refunds are allowed until the charge is used up."""
        self.assertEqual(self.refund(300)["amount"], 300)
        self.assertEqual(self.refund(750)["amount"], 750)

        with self.assertRaises(InvalidRequestError):
            self.refund(1)

    def test_omitted_amount_refunds_the_remainder(self) -> None:
        """After a partial refund, no amount refunds what is left."""
        self.refund(300)

        self.assertEqual(self.refund()["amount"], 750)

    def test_over_refund_is_refused_and_stores_nothing(self) -> None:
        """More than the remaining amount raises ``InvalidRequestError``."""
        self.refund(1000)

        with self.assertRaises(InvalidRequestError) as caught:
            self.refund(51)

        self.assertIn("remaining", caught.exception.message)
        self.assertEqual(db_session.scalar(sa.select(sa.func.count()).select_from(StripelyRefund)), 1)
        db_session.remove()

    def test_full_refund_twice_is_refused(self) -> None:
        """A fully refunded charge cannot be refunded again."""
        self.refund()

        with self.assertRaises(InvalidRequestError):
            self.refund()

    def test_bad_amount_and_unknown_charge(self) -> None:
        """A non-positive amount and an unknown charge raise ``InvalidRequestError``."""
        with self.assertRaises(InvalidRequestError):
            self.refund(0)

        with self.assertRaises(InvalidRequestError):
            refunds.create_refund(self.ctx, charge_id="ch_missing")
