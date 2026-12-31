"""Tests for the nightly purge of soft-deleted rows."""

import datetime as dt
from unittest import mock

import sqlalchemy as sa

from atlas_voyages.core.maintenance.purge import main, purge_soft_deleted
from atlas_voyages.models import (
    LedgerEntry,
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    Refund,
)
from atlas_voyages.models.core import db_session, soft_delete

from ...models.support import DomainTestCase

NOW = dt.datetime(2026, 8, 10, 3, 0, tzinfo=dt.UTC)


class PurgeTests(DomainTestCase):
    """:func:`atlas_voyages.core.maintenance.purge.purge_soft_deleted`."""

    def rows(self, model: type) -> int:
        """Count rows of a model, deleted ones included."""
        try:
            return db_session.scalar(
                sa.select(sa.func.count()).select_from(model).execution_options(include_deleted=True)
            )
        finally:
            db_session.remove()

    def test_removes_marked_rows_and_keeps_live_ones(self) -> None:
        """A marked card and its tokens go. Everything else stays."""
        soft_delete(self.method, now=NOW - dt.timedelta(hours=5))
        db_session.commit()

        removed = purge_soft_deleted(now=NOW)

        self.assertEqual((removed["payment_method"], removed["payment_method_token"]), (1, 1))
        self.assertEqual(sum(removed.values()), 2)
        self.assertEqual((self.rows(PaymentMethod), self.rows(PaymentMethodToken)), (0, 0))
        self.assertEqual((self.rows(Payment), self.rows(Refund)), (1, 1))

    def test_history_survives_with_a_null_link(self) -> None:
        """The payment of a purged card stays, with ``payment_method_id`` set to NULL."""
        soft_delete(self.method)
        db_session.commit()
        purge_soft_deleted()
        payment = db_session.scalar(sa.select(Payment))

        self.assertIsNone(payment.payment_method_id)
        self.assertIsNone(payment.deleted_at)
        db_session.remove()

    def test_purging_a_payment_removes_attempts_and_refunds_but_not_the_ledger(self) -> None:
        """Payment, attempts and refunds go, children counted first. The ledger stays."""
        soft_delete(self.payment)
        db_session.commit()
        removed = purge_soft_deleted()

        self.assertEqual((removed["refund"], removed["payment_attempt"], removed["payment"]), (1, 1, 1))
        self.assertEqual((self.rows(Refund), self.rows(PaymentAttempt), self.rows(Payment)), (0, 0, 0))
        self.assertEqual(self.rows(LedgerEntry), 2)
        self.assertNotIn("ledger_entry", removed)

        entries = db_session.scalars(sa.select(LedgerEntry)).all()
        self.assertEqual(sorted(e.amount_minor for e in entries), [-500, 1050])
        self.assertEqual({e.payment_id for e in entries}, {None})
        db_session.remove()

    def test_retention_keeps_recent_rows(self) -> None:
        """Rows marked less than ``retention`` ago are kept."""
        soft_delete(self.payment, now=NOW - dt.timedelta(hours=1))
        db_session.commit()

        self.assertEqual(sum(purge_soft_deleted(retention=dt.timedelta(days=1), now=NOW).values()), 0)
        self.assertEqual(self.rows(Payment), 1)
        self.assertEqual(purge_soft_deleted(retention=dt.timedelta(minutes=30), now=NOW)["payment"], 1)

    def test_second_run_deletes_nothing(self) -> None:
        """The job is safe to run again."""
        soft_delete(self.payment)
        db_session.commit()
        purge_soft_deleted()

        self.assertEqual(sum(purge_soft_deleted().values()), 0)

    def test_failure_rolls_everything_back(self) -> None:
        """If one delete fails, no table is purged."""
        soft_delete(self.payment)
        soft_delete(self.method)
        db_session.commit()
        real = db_session.execute
        calls = []

        def fail_on_third(*args, **kwargs):
            calls.append(1)

            if len(calls) == 3:
                raise RuntimeError("boom")

            return real(*args, **kwargs)

        with mock.patch.object(type(db_session()), "execute", side_effect=fail_on_third), self.assertRaises(RuntimeError):
            purge_soft_deleted()

        self.assertEqual((self.rows(Payment), self.rows(PaymentMethod)), (1, 1))

    def test_main_needs_a_database_url(self) -> None:
        """The command refuses to run without ``DATABASE_URL``."""
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(main(), 2)
