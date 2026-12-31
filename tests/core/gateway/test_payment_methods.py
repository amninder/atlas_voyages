"""Tests for ``atlas_voyages.core.payment_methods.service``."""

from __future__ import annotations

import sqlalchemy as sa

from atlas_voyages.core.gateway.errors import CardRejected, UpstreamUnavailable
from atlas_voyages.core.payment_methods.service import create_payment_method
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import CardDetails
from atlas_voyages.models import PaymentMethod, PaymentMethodToken, Psp
from atlas_voyages.models.core import Model
from atlas_voyages.models.enums import AttemptOutcome as O

from .support import CARD, GatewayTestCase


class PaymentMethodTests(GatewayTestCase):
    """Saving a card as one token per PSP."""

    def test_card_is_tokenized_at_every_psp(self) -> None:
        """Both vendors issue a token and the answer says so."""
        view = create_payment_method(self.ctx, CARD)

        self.assertEqual(view["psps"], {"stripely": "succeeded", "adyenta": "succeeded"})
        self.assertEqual((view["brand"], view["last4"], view["exp_month"], view["exp_year"]), ("visa", "4242", 8, 2029))
        self.assertEqual(self.count(PaymentMethodToken), 4)  # two cards: the one from setUp and this

    def test_tokens_are_stored_per_vendor(self) -> None:
        """Each token belongs to the PSP that issued it."""
        view = create_payment_method(self.ctx, CARD)
        rows = self.query(
            sa.select(Psp.code, PaymentMethodToken.token)
            .join(Psp, Psp.id == PaymentMethodToken.psp_id)
            .where(PaymentMethodToken.payment_method_id == view["id"])
            .order_by(Psp.priority)
        )

        self.assertEqual([(code, token.split("-")[1]) for code, token in rows], [("stripely", "stripely"), ("adyenta", "adyenta")])

    def test_a_card_is_saved_when_one_psp_fails(self) -> None:
        """The answer shows which PSP has no token, so Atlas knows fallback is limited."""
        self.adyenta.token_outcome = O.UNAVAILABLE
        view = create_payment_method(self.ctx, CARD)

        self.assertEqual(view["psps"], {"stripely": "succeeded", "adyenta": "unavailable"})
        self.assertEqual(self.query(sa.select(sa.func.count()).select_from(PaymentMethodToken).where(PaymentMethodToken.payment_method_id == view["id"]))[0][0], 1)

    def test_a_card_every_psp_refuses_is_rejected_and_not_saved(self) -> None:
        """All answers are 'invalid': the card details are bad."""
        self.stripely.token_outcome = self.adyenta.token_outcome = O.INVALID_REQUEST
        before = self.count(PaymentMethod)

        with self.assertRaisesRegex(CardRejected, "says invalid_request"):
            create_payment_method(self.ctx, CARD)

        self.assertEqual(self.count(PaymentMethod), before)

    def test_no_token_for_other_reasons_is_a_bad_gateway(self) -> None:
        """Vendors that are down, or a mix of refusal and failure, are not the card's fault."""
        for name, (first, second) in {
            "down": (O.UNAVAILABLE, O.UNAVAILABLE),
            "mixed": (O.INVALID_REQUEST, O.UNAVAILABLE),
            "unknown": (O.UNKNOWN, O.UNKNOWN),
        }.items():
            with self.subTest(case=name):
                self.stripely.token_outcome, self.adyenta.token_outcome = first, second

                with self.assertRaises(UpstreamUnavailable):
                    create_payment_method(self.ctx, CARD)

    def test_disabled_psps_and_psps_without_a_client_are_skipped(self) -> None:
        """Only enabled vendors with a client are asked."""
        with unit_of_work() as session:
            session.scalar(sa.select(Psp).where(Psp.code == "adyenta")).is_enabled = False

        before = self.adyenta._tokens
        view = create_payment_method(self.ctx, CARD)

        self.assertEqual(view["psps"], {"stripely": "succeeded"})
        self.assertEqual(self.adyenta._tokens, before)

        ctx = self.ctx.__class__(self.ctx.settings, {}, now=self.ctx.now)

        with self.assertRaises(UpstreamUnavailable):
            create_payment_method(ctx, CARD)

    def test_a_crashing_client_counts_as_unknown(self) -> None:
        """An exception is not a 500 for the caller. The other PSP still works."""
        self.stripely.tokenize = lambda card: 1 / 0
        view = create_payment_method(self.ctx, CARD)

        self.assertEqual(view["psps"], {"stripely": "unknown", "adyenta": "succeeded"})

    def test_last4_falls_back_to_the_card(self) -> None:
        """If the vendor returns no last four digits, they come from the card."""
        from atlas_voyages.integrations import TokenResult

        self.stripely.tokenize = lambda card: TokenResult(O.SUCCEEDED, token="tok-x")
        self.adyenta.token_outcome = O.UNAVAILABLE
        view = create_payment_method(self.ctx, CARD)

        self.assertEqual((view["brand"], view["last4"]), ("unknown", "4242"))

    def test_the_card_number_and_code_are_never_stored(self) -> None:
        """Nothing in any table, and nothing in the answer, holds the number or the code."""
        card = CardDetails("4242424242424242", 8, 2029, "7413")
        view = create_payment_method(self.ctx, card)

        with unit_of_work() as session:
            dump = " ".join(
                str(row)
                for table in Model.metadata.tables
                for row in session.execute(sa.text(f"select * from {table}")).all()
            )

        for secret in ("4242424242424242", "7413"):
            self.assertNotIn(secret, dump)
            self.assertNotIn(secret, repr(view))
        self.assertIn("4242", dump)  # only the last four
