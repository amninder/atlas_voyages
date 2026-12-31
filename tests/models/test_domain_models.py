import datetime as dt

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.models import (
    LedgerEntry,
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    PspCurrency,
    PspRegion,
    Refund,
)
from atlas_voyages.models.core import db_session
from atlas_voyages.models.enums import Region

from .support import TABLES, DomainTestCase


class DeleteRuleTests(DomainTestCase):
    def test_deleting_card_nulls_the_payment_and_cascades_tokens(self) -> None:
        self.delete(self.method)

        self.assertEqual(self.count(PaymentMethodToken), 0)
        self.assertEqual(self.count(Payment), 1)
        self.assertIsNone(self.payment.payment_method_id)
        self.assertIsNone(self.attempt.payment_method_token_id)

    def test_deleting_psp_cascades_owned_rows_and_nulls_history(self) -> None:
        self.delete(self.psp)

        self.assertEqual(self.count(PaymentMethodToken), 0)
        self.assertEqual((self.count(PspCurrency), self.count(PspRegion)), (0, 0))
        self.assertEqual(self.count(PaymentAttempt), 1)
        self.assertIsNone(self.attempt.psp_id)
        self.assertIsNone(self.payment.requested_psp_id)
        self.assertEqual(self.count(LedgerEntry), 2)
        self.assertIsNone(self.charge_entry.psp_id)
        self.assertEqual(self.charge_entry.psp_code, "stripely")

    def test_deleting_token_nulls_attempt(self) -> None:
        self.delete(self.token)

        self.assertEqual(self.count(PaymentAttempt), 1)
        self.assertIsNone(self.attempt.payment_method_token_id)

    def test_deleting_payment_cascades_attempts_and_refunds_but_keeps_the_ledger(self) -> None:
        self.delete(self.payment)

        self.assertEqual((self.count(PaymentAttempt), self.count(Refund)), (0, 0))
        self.assertEqual(self.count(LedgerEntry), 2)

        for entry in (self.charge_entry, self.refund_entry):
            self.assertEqual(
                (entry.payment_id, entry.payment_attempt_id, entry.refund_id), (None, None, None)
            )

        self.assertEqual(
            db_session.scalar(sa.select(sa.func.sum(LedgerEntry.amount_minor))), 550
        )

    def test_every_foreign_key_has_an_explicit_delete_rule(self) -> None:
        for table in TABLES:
            for fk in table.foreign_keys:
                with self.subTest(table=table.name, column=fk.parent.name):
                    self.assertIn(fk.ondelete, {"CASCADE", "SET NULL", "RESTRICT"})

    def test_ledger_links_never_cascade(self) -> None:
        for fk in LedgerEntry.__table__.foreign_keys:
            with self.subTest(column=fk.parent.name):
                self.assertEqual(fk.ondelete, "SET NULL")


class ConstraintTests(DomainTestCase):
    def commit_fails(self) -> None:
        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

        db_session.rollback()

    def payment_args(self, **overrides) -> dict:
        args = {
            "idempotency_key": "pay-key-2", "merchant_reference": "BKG-2", "region": Region.EU,
            "currency": "EUR", "amount_minor": 100,
            "deadline_at": dt.datetime(2026, 8, 10, 12, 5, tzinfo=dt.UTC),
        }  # fmt: skip
        args.update(overrides)
        return args

    def test_one_token_per_card_and_psp(self) -> None:
        db_session.add(
            PaymentMethodToken(payment_method=self.method, psp=self.psp, token="tok_other")
        )
        self.commit_fails()

    def test_same_token_cannot_belong_to_two_cards(self) -> None:
        other = PaymentMethod(brand="visa", last4="1111", exp_month=1, exp_year=2030)
        db_session.add(PaymentMethodToken(payment_method=other, psp=self.psp, token="tok_st_test"))
        self.commit_fails()

    def test_attempt_idempotency_key_is_unique_per_psp(self) -> None:
        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.other_psp, sequence=2,
                idempotency_key="key-1", currency="USD", amount_minor=1050,
            )
        )  # fmt: skip
        db_session.commit()

        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.psp, sequence=3,
                idempotency_key="key-1", currency="USD", amount_minor=1050,
            )
        )  # fmt: skip
        self.commit_fails()

    def test_attempt_sequence_is_unique_per_payment(self) -> None:
        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.other_psp, sequence=1,
                idempotency_key="key-2", currency="USD", amount_minor=1050,
            )
        )  # fmt: skip
        self.commit_fails()

    def test_payment_idempotency_key_is_unique(self) -> None:
        db_session.add(Payment(**self.payment_args(idempotency_key="pay-key-1")))
        self.commit_fails()

    def test_payment_amount_must_be_positive(self) -> None:
        for amount in (0, -5):
            with self.subTest(amount=amount):
                db_session.add(Payment(**self.payment_args(amount_minor=amount)))
                self.commit_fails()

    def test_refund_idempotency_key_is_unique(self) -> None:
        db_session.add(
            Refund(attempt=self.attempt, idempotency_key="refund-key-1", currency="USD", amount_minor=1)
        )
        self.commit_fails()


class RelationshipTests(DomainTestCase):
    def test_navigation(self) -> None:
        self.assertIs(self.refund.attempt.payment.payment_method, self.method)
        self.assertEqual(self.method.tokens[0].token, "tok_st_test")
        self.assertEqual([a.sequence for a in self.payment.attempts], [1])
        self.assertEqual(len(self.payment.ledger_entries), 2)
        self.assertEqual(self.refund.ledger_entries, [self.refund_entry])
        self.assertEqual(self.psp.regions[0].region, Region.US)

    def test_defaults_come_from_the_database(self) -> None:
        self.assertEqual(self.payment.status, "pending")
        self.assertFalse(self.payment.allow_fallback)
        self.assertEqual(self.psp.priority, 100)
        self.assertTrue(self.psp.is_enabled)
