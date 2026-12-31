"""Tests for the domain models: delete rules, uniqueness and relationships."""

import unittest

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc
from sqlalchemy import event
from sqlalchemy.pool import StaticPool

from atlas_voyages import models
from atlas_voyages.models import (
    Booking,
    BookingItem,
    Customer,
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    Psp,
    PspCurrency,
    Refund,
    Supplier,
)
from atlas_voyages.models.core import Model, configure_engines, db_session, engines
from atlas_voyages.models.enums import AttemptOutcome, ProductType

TABLES = [getattr(models, name).__table__ for name in models.__all__]


def _enable_foreign_keys(dbapi_connection, _record) -> None:
    """Make SQLite enforce foreign keys, so ON DELETE rules really run."""
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


class DomainTestCase(unittest.TestCase):
    """Creates the domain tables on in-memory SQLite with foreign keys enforced."""

    def setUp(self) -> None:
        """Create the engine and the tables, and seed one connected object graph."""
        configure_engines(
            {None: "sqlite://"},
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        event.listen(engines[None], "connect", _enable_foreign_keys)
        engines[None].dispose()
        Model.metadata.create_all(engines[None], tables=TABLES)
        self.addCleanup(self._cleanup)

        self.customer = Customer(email="ada@example.com", full_name="Ada Test")
        self.psp = Psp(code="stripely", name="Stripely")
        self.other_psp = Psp(code="adyenta", name="Adyenta")
        self.supplier = Supplier(
            code="delta", name="Delta", product_type=ProductType.FLIGHT
        )
        self.method = PaymentMethod(
            customer=self.customer, brand="visa", last4="4242", exp_month=8, exp_year=2029
        )
        self.token = PaymentMethodToken(
            payment_method=self.method, psp=self.psp, token="tok_st_test"
        )
        self.booking = Booking(
            reference="BKG-1", customer=self.customer, currency="USD", total_amount_minor=1050
        )
        self.item = BookingItem(
            booking=self.booking,
            supplier=self.supplier,
            product_type=ProductType.FLIGHT,
            description="JFK-LHR",
            currency="USD",
            amount_minor=1050,
        )
        self.payment = Payment(
            booking=self.booking,
            customer=self.customer,
            requested_psp=self.psp,
            currency="USD",
            amount_minor=1050,
        )
        self.attempt = PaymentAttempt(
            payment=self.payment,
            psp=self.psp,
            token=self.token,
            sequence=1,
            idempotency_key="key-1",
            currency="USD",
            amount_minor=1050,
            outcome=AttemptOutcome.SUCCEEDED,
            psp_transaction_id="ch_test",
        )
        self.refund = Refund(attempt=self.attempt, currency="USD", amount_minor=500)
        db_session.add_all(
            [self.other_psp, self.item, self.refund, PspCurrency(psp=self.psp, currency="USD")]
        )
        db_session.commit()

    def _cleanup(self) -> None:
        db_session.remove()
        Model.metadata.drop_all(engines[None], tables=TABLES)
        configure_engines({})

    def delete(self, obj: Model) -> None:
        """Delete a row with SQL, so only the database's ON DELETE rule acts."""
        table = type(obj).__table__
        db_session.execute(sa.delete(table).where(table.c.id == obj.id))
        db_session.commit()
        db_session.expire_all()

    def count(self, cls: type[Model]) -> int:
        """Return the number of rows of a model."""
        return db_session.scalar(sa.select(sa.func.count()).select_from(cls))


class DeleteRuleTests(DomainTestCase):
    """ON DELETE CASCADE removes owned rows. ON DELETE SET NULL keeps the row."""

    def test_deleting_customer_cascades_cards_and_nulls_history(self) -> None:
        """Cards and tokens go. Bookings and payments stay with a NULL customer."""
        self.delete(self.customer)

        self.assertEqual(self.count(PaymentMethod), 0)
        self.assertEqual(self.count(PaymentMethodToken), 0)
        self.assertEqual(self.count(Booking), 1)
        self.assertIsNone(self.booking.customer_id)
        self.assertEqual(self.count(Payment), 1)
        self.assertIsNone(self.payment.customer_id)

    def test_deleting_booking_cascades_items_and_nulls_payment(self) -> None:
        """Items go. The payment stays for the books with a NULL booking."""
        self.delete(self.booking)

        self.assertEqual(self.count(BookingItem), 0)
        self.assertEqual(self.count(Payment), 1)
        self.assertIsNone(self.payment.booking_id)

    def test_deleting_supplier_nulls_item(self) -> None:
        """The booking item stays and loses its supplier."""
        self.delete(self.supplier)

        self.assertEqual(self.count(BookingItem), 1)
        self.assertIsNone(self.item.supplier_id)

    def test_deleting_psp_cascades_tokens_and_nulls_history(self) -> None:
        """Tokens and currencies go. Attempts and payments stay with a NULL PSP."""
        self.delete(self.psp)

        self.assertEqual(self.count(PaymentMethodToken), 0)
        self.assertEqual(self.count(PspCurrency), 0)
        self.assertEqual(self.count(PaymentAttempt), 1)
        self.assertIsNone(self.attempt.psp_id)
        self.assertIsNone(self.attempt.payment_method_token_id)
        self.assertIsNone(self.payment.requested_psp_id)

    def test_deleting_token_nulls_attempt(self) -> None:
        """The attempt stays and loses its token."""
        self.delete(self.token)

        self.assertEqual(self.count(PaymentAttempt), 1)
        self.assertIsNone(self.attempt.payment_method_token_id)

    def test_deleting_payment_cascades_attempts_and_refunds(self) -> None:
        """Attempts and their refunds go with the payment."""
        self.delete(self.payment)

        self.assertEqual(self.count(PaymentAttempt), 0)
        self.assertEqual(self.count(Refund), 0)

    def test_every_foreign_key_has_an_explicit_delete_rule(self) -> None:
        """No foreign key is left on the database default (NO ACTION)."""
        for table in TABLES:
            for fk in table.foreign_keys:
                with self.subTest(table=table.name, column=fk.parent.name):
                    self.assertIn(fk.ondelete, {"CASCADE", "SET NULL", "RESTRICT"})


class ConstraintTests(DomainTestCase):
    """Uniqueness rules that keep PSP data consistent."""

    def test_one_token_per_card_and_psp(self) -> None:
        """A card cannot have two tokens at the same PSP."""
        db_session.add(
            PaymentMethodToken(payment_method=self.method, psp=self.psp, token="tok_other")
        )

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_same_token_cannot_belong_to_two_cards(self) -> None:
        """A PSP token identifies one card only."""
        other = PaymentMethod(
            customer=self.customer, brand="visa", last4="1111", exp_month=1, exp_year=2030
        )
        db_session.add(PaymentMethodToken(payment_method=other, psp=self.psp, token="tok_st_test"))

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_idempotency_key_is_unique_per_psp(self) -> None:
        """Reusing a key at the same PSP is rejected, at another PSP it is fine."""
        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.other_psp, sequence=2,
                idempotency_key="key-1", currency="USD", amount_minor=1050,
            )
        )
        db_session.commit()

        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.psp, sequence=3,
                idempotency_key="key-1", currency="USD", amount_minor=1050,
            )
        )

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_attempt_sequence_is_unique_per_payment(self) -> None:
        """Two attempts of one payment cannot share a sequence number."""
        db_session.add(
            PaymentAttempt(
                payment=self.payment, psp=self.other_psp, sequence=1,
                idempotency_key="key-2", currency="USD", amount_minor=1050,
            )
        )

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_booking_reference_is_unique(self) -> None:
        """A booking reference identifies one booking."""
        db_session.add(Booking(reference="BKG-1", currency="USD", total_amount_minor=1))

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()


class RelationshipTests(DomainTestCase):
    """The ORM relationships line up with the foreign keys."""

    def test_navigation(self) -> None:
        """Walk from a refund up to the customer and down to the token."""
        self.assertIs(self.refund.attempt.payment.booking.customer, self.customer)
        self.assertEqual(self.customer.payment_methods[0].tokens[0].token, "tok_st_test")
        self.assertEqual([a.sequence for a in self.payment.attempts], [1])

    def test_defaults_come_from_the_database(self) -> None:
        """Status and priority defaults are set by the database."""
        self.assertEqual(self.booking.status, "pending")
        self.assertEqual(self.payment.status, "pending")
        self.assertEqual(self.psp.priority, 100)
        self.assertTrue(self.psp.is_enabled)


if __name__ == "__main__":
    unittest.main()
