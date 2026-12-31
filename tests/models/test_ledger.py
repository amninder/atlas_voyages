"""Tests for the ledger: signs, uniqueness, immutability and the net-per-currency query."""

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.models import LedgerEntry
from atlas_voyages.models.core import db_session
from atlas_voyages.models.enums import LedgerEntryType
from atlas_voyages.models.ledger import LedgerImmutableError

from .support import DomainTestCase


class LedgerTests(DomainTestCase):
    """:class:`~atlas_voyages.models.ledger.LedgerEntry`."""

    def add_entry(self, **overrides) -> LedgerEntry:
        """Add a charge entry for a new payment's worth of money at the other PSP."""
        args = {
            "entry_type": LedgerEntryType.CHARGE, "amount_minor": 2000, "currency": "EUR",
            "psp_code": "adyenta", "psp": self.other_psp,
        }  # fmt: skip
        args.update(overrides)
        entry = LedgerEntry(**args)
        db_session.add(entry)
        return entry

    def test_sign_must_match_the_type(self) -> None:
        """Charges are positive. Refunds and fees are negative. Zero is never allowed."""
        cases = {
            "negative charge": (LedgerEntryType.CHARGE, -1),
            "zero charge": (LedgerEntryType.CHARGE, 0),
            "positive refund": (LedgerEntryType.REFUND, 1),
            "positive fee": (LedgerEntryType.FEE, 1),
            "zero fee": (LedgerEntryType.FEE, 0),
        }

        for name, (entry_type, amount) in cases.items():
            with self.subTest(case=name):
                self.add_entry(entry_type=entry_type, amount_minor=amount)

                with self.assertRaises(sa_exc.IntegrityError):
                    db_session.commit()

                db_session.rollback()

    def test_valid_signs_are_accepted(self) -> None:
        """A charge is positive and a refund and a fee are negative."""
        self.add_entry(entry_type=LedgerEntryType.REFUND, amount_minor=-5)
        self.add_entry(entry_type=LedgerEntryType.FEE, amount_minor=-30)
        db_session.commit()

        self.assertEqual(db_session.scalar(sa.select(sa.func.count()).select_from(LedgerEntry)), 4)

    def test_an_attempt_is_charged_to_the_ledger_once(self) -> None:
        """Posting the charge of the same attempt twice is refused."""
        self.add_entry(attempt=self.attempt, amount_minor=1050)

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_a_refund_is_posted_once(self) -> None:
        """Posting the same refund twice is refused."""
        self.add_entry(entry_type=LedgerEntryType.REFUND, amount_minor=-500, refund=self.refund)

        with self.assertRaises(sa_exc.IntegrityError):
            db_session.commit()

    def test_one_charge_per_attempt_but_many_refunds(self) -> None:
        """Partial refunds are separate entries on the same attempt."""
        from atlas_voyages.models import Refund

        second = Refund(attempt=self.attempt, idempotency_key="refund-key-2", currency="USD", amount_minor=100)
        db_session.add(second)
        self.add_entry(entry_type=LedgerEntryType.REFUND, amount_minor=-100, attempt=self.attempt, refund=second)
        db_session.commit()

        kinds = db_session.scalars(sa.select(LedgerEntry.entry_type).where(LedgerEntry.payment_attempt_id == self.attempt.id)).all()
        self.assertEqual(sorted(k.value for k in kinds), ["charge", "refund", "refund"])

    def test_a_fee_can_sit_next_to_the_charge_of_an_attempt(self) -> None:
        """Different entry types of one attempt do not clash."""
        self.add_entry(entry_type=LedgerEntryType.FEE, amount_minor=-30, attempt=self.attempt)
        db_session.commit()

    def test_entries_cannot_be_updated_or_deleted_through_the_orm(self) -> None:
        """The ledger is append-only."""
        self.charge_entry.amount_minor = 1
        with self.assertRaises(LedgerImmutableError):
            db_session.flush()
        db_session.rollback()

        db_session.delete(self.charge_entry)
        with self.assertRaises(LedgerImmutableError):
            db_session.flush()
        db_session.rollback()

        self.assertEqual(db_session.scalar(sa.select(LedgerEntry.amount_minor).order_by(LedgerEntry.id)), 1050)

    def test_net_per_currency_and_vendor(self) -> None:
        """Finance's question is one grouped sum: charges minus refunds minus fees."""
        self.add_entry(amount_minor=2000, currency="EUR")
        self.add_entry(entry_type=LedgerEntryType.REFUND, amount_minor=-500, currency="EUR")
        db_session.commit()

        per_currency = dict(
            db_session.execute(
                sa.select(LedgerEntry.currency, sa.func.sum(LedgerEntry.amount_minor)).group_by(
                    LedgerEntry.currency
                )
            ).all()
        )
        per_vendor = dict(
            db_session.execute(
                sa.select(LedgerEntry.psp_code, sa.func.sum(LedgerEntry.amount_minor)).group_by(
                    LedgerEntry.psp_code
                )
            ).all()
        )

        self.assertEqual(per_currency, {"USD": 550, "EUR": 1500})
        self.assertEqual(per_vendor, {"stripely": 550, "adyenta": 1500})

    def test_ledger_is_not_a_soft_delete_table(self) -> None:
        """The ledger has no ``deleted_at``, so it can never be hidden or purged."""
        self.assertNotIn("deleted_at", LedgerEntry.__table__.c)
