"""Tests for soft delete: the column, the guards, the filters and the partial indexes."""

import datetime as dt

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages import models
from atlas_voyages.models import (
    LedgerEntry,
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    Psp,
    PspHealthCheck,
    Refund,
)
from atlas_voyages.models.core import (
    HardDeleteError,
    SoftDeleteMixin,
    allow_hard_delete,
    db_session,
    soft_delete,
    soft_delete_tables,
)
from atlas_voyages.models.enums import PspHealthStatus

from .support import DomainTestCase

SOFT_MODELS = [PaymentMethod, PaymentMethodToken, Payment, PaymentAttempt, Refund, Psp]
STAMP = dt.datetime(2026, 8, 10, 12, 0, tzinfo=dt.UTC)


class SoftDeleteTestCase(DomainTestCase):
    """Adds helpers that can see soft-deleted rows."""

    def all_rows(self, model: type) -> list:
        """Return every row of a model, deleted ones included."""
        return db_session.scalars(
            sa.select(model).execution_options(include_deleted=True)
        ).all()


class ColumnTests(SoftDeleteTestCase):
    """The ``deleted_at`` column."""

    def test_models_that_have_it(self) -> None:
        """Exactly the important models are soft-delete models."""
        marked = {cls for name in models.__all__ if issubclass(cls := getattr(models, name), SoftDeleteMixin)}

        self.assertEqual(marked, set(SOFT_MODELS))
        self.assertEqual({t.name for t in soft_delete_tables()}, {m.__tablename__ for m in SOFT_MODELS})

    def test_column_is_a_nullable_datetime_with_no_default(self) -> None:
        """``deleted_at`` is a timezone-aware datetime, NULL by default."""
        for model in SOFT_MODELS:
            column = model.__table__.c.deleted_at

            with self.subTest(model=model.__name__):
                self.assertIsInstance(column.type, sa.DateTime)
                self.assertTrue(column.type.timezone)
                self.assertTrue(column.nullable)
                self.assertIsNone(column.server_default)
                self.assertIsNone(column.default.arg if column.default else None)

        for obj in (self.method, self.payment, self.refund):
            self.assertIsNone(obj.deleted_at)

    def test_other_tables_have_no_column(self) -> None:
        """Join, log and ledger tables are not soft-delete tables."""
        self.assertNotIn("deleted_at", PspHealthCheck.__table__.c)
        self.assertNotIn("deleted_at", LedgerEntry.__table__.c)


class SoftDeleteTests(SoftDeleteTestCase):
    """:func:`~atlas_voyages.models.core.soft_delete`."""

    def test_marks_the_row_and_keeps_it(self) -> None:
        """The row stays in the table with the timestamp."""
        soft_delete(self.payment, now=STAMP)
        db_session.commit()

        row = self.all_rows(Payment)[0]
        self.assertEqual(row.deleted_at.replace(tzinfo=dt.UTC), STAMP)

    def test_defaults_to_the_current_utc_time(self) -> None:
        """Without ``now`` the timestamp is the current time."""
        before = dt.datetime.now(dt.UTC)
        soft_delete(self.payment)
        db_session.commit()

        self.assertGreaterEqual(self.all_rows(Payment)[0].deleted_at.replace(tzinfo=dt.UTC), before)

    def test_owned_rows_are_marked_with_it(self) -> None:
        """A payment takes its attempts and refunds, a card its tokens, a PSP its tokens."""
        soft_delete(self.payment, now=STAMP)
        soft_delete(self.method, now=STAMP)
        soft_delete(self.psp, now=STAMP)
        db_session.commit()

        for model in (PaymentAttempt, Refund, PaymentMethodToken):
            with self.subTest(model=model.__name__):
                self.assertTrue(all(r.deleted_at is not None for r in self.all_rows(model)))

    def test_rows_that_are_only_linked_are_not_marked(self) -> None:
        """Deleting a card leaves the payments made with it alone."""
        soft_delete(self.method, now=STAMP)
        db_session.commit()

        self.assertIsNone(self.all_rows(Payment)[0].deleted_at)

    def test_the_ledger_is_never_touched(self) -> None:
        """Soft-deleting a payment does not hide or change its ledger entries."""
        soft_delete(self.payment, now=STAMP)
        db_session.commit()
        db_session.expire_all()

        entries = db_session.scalars(sa.select(LedgerEntry)).all()
        self.assertEqual(sorted(e.amount_minor for e in entries), [-500, 1050])
        self.assertTrue(all(e.payment_id == self.payment.id for e in entries))

    def test_first_timestamp_is_kept(self) -> None:
        """Marking twice does not move the timestamp."""
        soft_delete(self.payment, now=STAMP)
        soft_delete(self.payment, now=STAMP + dt.timedelta(days=1))
        db_session.commit()

        self.assertEqual(self.all_rows(Payment)[0].deleted_at.replace(tzinfo=dt.UTC), STAMP)


class VisibilityTests(SoftDeleteTestCase):
    """Soft-deleted rows are hidden unless asked for."""

    def setUp(self) -> None:
        """Soft-delete the payment."""
        super().setUp()
        self.payment_id = self.payment.id
        soft_delete(self.payment)
        db_session.commit()
        db_session.expire_all()

    def test_select_get_and_count_skip_deleted_rows(self) -> None:
        """Queries behave as if the row is gone."""
        self.assertEqual(db_session.scalars(sa.select(Payment)).all(), [])
        self.assertIsNone(db_session.scalar(sa.select(Payment).where(Payment.id == self.payment_id)))
        self.assertEqual(db_session.scalar(sa.select(sa.func.count()).select_from(Payment)), 0)
        self.assertEqual(db_session.scalars(sa.select(PaymentAttempt)).all(), [])

    def test_get_by_primary_key_skips_deleted_rows(self) -> None:
        """``session.get`` does not return it once it has left the session."""
        db_session.expunge_all()

        self.assertIsNone(db_session.get(Payment, self.payment_id))

    def test_relationships_skip_deleted_rows(self) -> None:
        """A card's ``payments`` do not list deleted rows."""
        db_session.expunge_all()
        method = db_session.scalar(sa.select(PaymentMethod))

        self.assertEqual(method.payments, [])

    def test_include_deleted_shows_them(self) -> None:
        """The execution option brings deleted rows back."""
        rows = db_session.scalars(sa.select(Payment).execution_options(include_deleted=True)).all()

        self.assertEqual([r.id for r in rows], [self.payment_id])

    def test_joins_skip_deleted_rows(self) -> None:
        """A joined select hides rows of a deleted table too."""
        rows = db_session.execute(
            sa.select(PaymentMethod.id).join(Payment, Payment.payment_method_id == PaymentMethod.id)
        ).all()

        self.assertEqual(rows, [])


class HardDeleteGuardTests(SoftDeleteTestCase):
    """The application cannot issue a real ``DELETE``."""

    def test_session_delete_is_refused(self) -> None:
        """``session.delete`` raises at flush and the row survives."""
        db_session.delete(self.payment)

        with self.assertRaises(HardDeleteError):
            db_session.flush()

        db_session.rollback()
        self.assertEqual(len(self.all_rows(Payment)), 1)

    def test_orphaning_a_child_is_refused(self) -> None:
        """Removing an attempt from ``payment.attempts`` would delete it, so it is refused."""
        self.payment.attempts.remove(self.attempt)

        with self.assertRaises(HardDeleteError):
            db_session.flush()

        db_session.rollback()
        self.assertEqual(len(self.all_rows(PaymentAttempt)), 1)

    def test_bulk_deletes_are_refused(self) -> None:
        """Both ORM and table ``delete()`` statements are refused for every soft table."""
        for model in SOFT_MODELS:
            for statement in (sa.delete(model), sa.delete(model.__table__)):
                with self.subTest(model=model.__name__), self.assertRaises(HardDeleteError):
                    db_session.execute(statement)

        self.assertEqual(len(self.all_rows(Payment)), 1)
        self.assertEqual(len(self.all_rows(Refund)), 1)

    def test_allow_hard_delete_lifts_the_guard_only_inside_the_block(self) -> None:
        """Inside the block a delete works, and the guard is back afterwards."""
        with allow_hard_delete():
            db_session.execute(sa.delete(Refund))

        self.assertEqual(self.all_rows(Refund), [])

        with self.assertRaises(HardDeleteError):
            db_session.execute(sa.delete(Payment))

    def test_other_tables_can_still_be_deleted(self) -> None:
        """Log tables are not protected."""
        db_session.add(PspHealthCheck(psp_id=self.psp.id, status=PspHealthStatus.UP))
        db_session.commit()
        db_session.execute(sa.delete(PspHealthCheck))
        db_session.commit()

        self.assertEqual(db_session.scalars(sa.select(PspHealthCheck)).all(), [])


class PartialUniqueTests(SoftDeleteTestCase):
    """Unique values are freed at soft delete, but still unique among live rows."""

    def test_psp_code_and_token_can_be_reused_after_soft_delete(self) -> None:
        """A new PSP may take a deleted PSP's code, and a new token the old token's value."""
        soft_delete(self.psp)
        db_session.commit()
        new_psp = Psp(code="stripely", name="Stripely 2")
        db_session.add(new_psp)
        db_session.add(PaymentMethodToken(payment_method=self.method, psp=new_psp, token="tok_st_test"))
        db_session.commit()

        self.assertEqual(len(self.all_rows(Psp)), 3)

    def test_live_rows_stay_unique(self) -> None:
        """Two live PSPs cannot share a code."""
        db_session.add(Psp(code="stripely", name="Copy"))

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_payment_idempotency_key_is_never_reused(self) -> None:
        """A payment's key stays unique across deleted rows, so a retry cannot double-charge."""
        soft_delete(self.payment)
        db_session.commit()
        db_session.add(
            Payment(
                idempotency_key="pay-key-1", merchant_reference="BKG-1", region="us",
                currency="USD", amount_minor=1, deadline_at=STAMP,
            )
        )  # fmt: skip

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()
