"""Tests that every factory in ``tests/fixtures`` builds a valid, saved object."""

import unittest

import sqlalchemy as sa
from sqlalchemy.pool import StaticPool

from atlas_voyages.constants.adyenta import ADYENTA_BIND_KEY
from atlas_voyages.constants.stripely import STRIPELY_BIND_KEY
from atlas_voyages.models import Payment
from atlas_voyages.models import adyenta as _adyenta  # noqa: F401  (registers the tables)
from atlas_voyages.models import stripely as _stripely  # noqa: F401  (registers the tables)
from atlas_voyages.models.core import (
    Model,
    SoftDeleteMixin,
    configure_engines,
    db_session,
    engines,
    get_metadata,
    soft_delete,
)
from tests import fixtures
from tests.fixtures.base import BaseFactory

from .support import TABLES

FACTORIES = [getattr(fixtures, name) for name in fixtures.__all__]


class FixtureTestCase(unittest.TestCase):
    """Starts an in-memory database with the gateway and sandbox tables."""

    def setUp(self) -> None:
        """Create one in-memory database per bind key and their tables."""
        configure_engines(
            {None: "sqlite://", STRIPELY_BIND_KEY: "sqlite://", ADYENTA_BIND_KEY: "sqlite://"},
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        Model.metadata.create_all(engines[None], tables=TABLES)
        get_metadata(STRIPELY_BIND_KEY).create_all(engines[STRIPELY_BIND_KEY])
        get_metadata(ADYENTA_BIND_KEY).create_all(engines[ADYENTA_BIND_KEY])
        self.addCleanup(self._cleanup)

    def _cleanup(self) -> None:
        db_session.remove()
        configure_engines({})


class FactoryTests(FixtureTestCase):
    """Every factory works on its own."""

    def test_every_model_class_has_a_factory(self) -> None:
        """No model of ``atlas_voyages.models`` (except ``core``) is missing a factory."""
        built = {factory._meta.model for factory in FACTORIES}
        mapped = {
            mapper.class_
            for mapper in Model.registry.mappers
            if mapper.class_.__module__.startswith("atlas_voyages.models.")
            and ".core" not in mapper.class_.__module__
        }

        self.assertEqual(mapped - built, set())

    def test_each_factory_creates_a_saved_object(self) -> None:
        """Each one makes a row, so its primary key is set after the flush."""
        for factory_class in FACTORIES:
            with self.subTest(factory=factory_class.__name__):
                obj = factory_class()
                state = sa.inspect(obj)

                self.assertTrue(state.persistent)
                self.assertIsNotNone(state.identity)

    def test_factories_are_unique_and_repeatable(self) -> None:
        """Calling a factory many times does not break a unique constraint."""
        for factory_class in FACTORIES:
            with self.subTest(factory=factory_class.__name__):
                factory_class.create_batch(3)

        db_session.commit()

    def test_factories_use_the_shared_session(self) -> None:
        """All of them inherit the base factory that saves through ``db_session``."""
        for factory_class in FACTORIES:
            with self.subTest(factory=factory_class.__name__):
                self.assertTrue(issubclass(factory_class, BaseFactory))
                self.assertIs(factory_class._meta.sqlalchemy_session, db_session)


class GraphTests(FixtureTestCase):
    """The factories build connected graphs."""

    def test_refund_builds_the_whole_chain(self) -> None:
        """A refund brings its attempt, payment, card and PSP."""
        refund = fixtures.RefundFactory()
        attempt = refund.attempt

        self.assertIsNotNone(attempt.payment.payment_method)
        self.assertIsNotNone(attempt.psp)
        self.assertIsNone(attempt.payment.requested_psp)

    def test_ledger_entry_builds_a_matching_charge(self) -> None:
        """The ledger fixture copies the PSP code and links the payment of its attempt."""
        entry = fixtures.LedgerEntryFactory()

        self.assertEqual(entry.psp_code, entry.attempt.psp.code)
        self.assertIs(entry.payment, entry.attempt.payment)
        self.assertEqual((entry.entry_type, entry.amount_minor), ("charge", 1050))

    def test_overrides_and_batches_share_a_parent(self) -> None:
        """Passing a parent reuses it."""
        payment = fixtures.PaymentFactory()
        attempts = fixtures.PaymentAttemptFactory.create_batch(2, payment=payment)

        self.assertEqual({a.payment_id for a in attempts}, {payment.id})
        self.assertEqual(len(payment.attempts), 2)

    def test_soft_delete_works_on_factory_objects(self) -> None:
        """Soft-delete models made by factories can be soft-deleted and hidden."""
        payment = fixtures.PaymentAttemptFactory().payment
        self.assertIsInstance(payment, SoftDeleteMixin)
        soft_delete(payment)
        db_session.commit()
        db_session.expunge_all()

        self.assertEqual(db_session.scalars(sa.select(Payment)).all(), [])

    def test_adyenta_refund_belongs_to_its_charge(self) -> None:
        """A refund transaction points at its charge, and the charge lists it."""
        charge = fixtures.AdyentaTransactionFactory()
        refund = fixtures.AdyentaTransactionFactory(
            kind="refund", result_code="REFUNDED", original_psp_reference=charge.psp_reference,
            token=None, amount_minor=500,
        )
        db_session.refresh(charge)

        self.assertEqual(charge.refunds, [refund])
        self.assertIsNone(refund.card_token)

    def test_stripely_chain(self) -> None:
        """A sandbox refund builds a charge and a token, with matching ids."""
        refund = fixtures.StripelyRefundFactory()

        self.assertEqual(refund.charge_id, refund.charge.id)
        self.assertEqual(refund.charge.source, refund.charge.token.id)
