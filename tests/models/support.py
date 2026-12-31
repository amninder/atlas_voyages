"""Shared test case for the gateway domain models."""

import datetime as dt
import unittest

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.pool import StaticPool

from atlas_voyages import models
from atlas_voyages.models import (
    LedgerEntry,
    Payment,
    PaymentAttempt,
    PaymentMethod,
    PaymentMethodToken,
    Psp,
    PspCurrency,
    PspRegion,
    Refund,
)
from atlas_voyages.models.core import (
    Model,
    allow_hard_delete,
    configure_engines,
    db_session,
    engines,
)
from atlas_voyages.models.enums import AttemptOutcome, LedgerEntryType, Region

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

        self.psp = Psp(code="stripely", name="Stripely")
        self.other_psp = Psp(code="adyenta", name="Adyenta")
        self.method = PaymentMethod(brand="visa", last4="4242", exp_month=8, exp_year=2029)
        self.token = PaymentMethodToken(
            payment_method=self.method, psp=self.psp, token="tok_st_test"
        )
        self.payment = Payment(
            idempotency_key="pay-key-1",
            merchant_reference="BKG-1",
            region=Region.US,
            payment_method=self.method,
            requested_psp=self.psp,
            currency="USD",
            amount_minor=1050,
            deadline_at=dt.datetime(2026, 8, 10, 12, 5, tzinfo=dt.UTC),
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
        self.refund = Refund(
            attempt=self.attempt, idempotency_key="refund-key-1", currency="USD", amount_minor=500
        )
        self.charge_entry = LedgerEntry(
            entry_type=LedgerEntryType.CHARGE, amount_minor=1050, currency="USD",
            psp_code="stripely", psp=self.psp, payment=self.payment, attempt=self.attempt,
        )  # fmt: skip
        self.refund_entry = LedgerEntry(
            entry_type=LedgerEntryType.REFUND, amount_minor=-500, currency="USD",
            psp_code="stripely", psp=self.psp, payment=self.payment, attempt=self.attempt,
            refund=self.refund,
        )  # fmt: skip
        db_session.add_all(
            [
                self.other_psp,
                self.charge_entry,
                self.refund_entry,
                PspCurrency(psp=self.psp, currency="USD"),
                PspRegion(psp=self.psp, region=Region.US),
            ]
        )
        db_session.commit()

    def _cleanup(self) -> None:
        db_session.remove()
        Model.metadata.drop_all(engines[None], tables=TABLES)
        configure_engines({})

    def delete(self, obj: Model) -> None:
        """Hard-delete a row with SQL, so only the database's ON DELETE rule acts."""
        table = type(obj).__table__
        with allow_hard_delete():
            db_session.execute(sa.delete(table).where(table.c.id == obj.id))

        db_session.commit()
        db_session.expire_all()

    def count(self, cls: type[Model]) -> int:
        """Return the number of rows of a model."""
        return db_session.scalar(sa.select(sa.func.count()).select_from(cls))
