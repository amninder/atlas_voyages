"""Tests for ``atlas_voyages.core.reports.service``."""

from __future__ import annotations

import datetime as dt

from atlas_voyages.core.gateway.errors import InvalidRequest
from atlas_voyages.core.refunds.service import RefundRequest, create_refund
from atlas_voyages.core.reports.service import net_report
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import RefundResult
from atlas_voyages.models import LedgerEntry
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import LedgerEntryType as T

from .support import GatewayTestCase, ok, out

DAY = dt.date(2026, 8, 10)
TODAY = dt.datetime.now(dt.UTC).date()  # rows written by the services are stamped by the database clock


class ReportTests(GatewayTestCase):
    """Net figures come from the ledger."""

    def entry(self, kind: T, amount: int, currency: str, psp: str, when: dt.datetime) -> None:
        """Add a ledger row on a chosen day."""
        with unit_of_work() as session:
            session.add(LedgerEntry(entry_type=kind, amount_minor=amount, currency=currency, psp_code=psp, occurred_at=when))

    def at(self, day: int, hour: int = 12) -> dt.datetime:
        """A UTC time in August 2026."""
        return dt.datetime(2026, 8, day, hour, tzinfo=dt.UTC)

    def test_empty_day(self) -> None:
        """No money, no rows."""
        report = net_report(self.ctx, DAY)

        self.assertEqual((report["totals"], report["by_psp"]), ([], []))
        self.assertEqual(report["unsettled"], {"payments_needing_reconciliation": [], "refunds_unknown": []})

    def test_net_per_currency_and_psp(self) -> None:
        """Refunds come off charges, currencies stay apart, fees are shown but not deducted."""
        self.entry(T.CHARGE, 1000, "USD", "stripely", self.at(10))
        self.entry(T.CHARGE, 500, "USD", "adyenta", self.at(10))
        self.entry(T.REFUND, -300, "USD", "stripely", self.at(10))
        self.entry(T.CHARGE, 700, "EUR", "adyenta", self.at(10))
        self.entry(T.FEE, -30, "USD", "stripely", self.at(10))

        report = net_report(self.ctx, DAY)
        usd = next(t for t in report["totals"] if t["currency"] == "USD")

        self.assertEqual([t["currency"] for t in report["totals"]], ["EUR", "USD"])
        self.assertEqual(
            (usd["charges_minor"], usd["refunds_minor"], usd["net_minor"], usd["fees_minor"], usd["charge_count"], usd["refund_count"]),
            (1500, 300, 1200, 30, 2, 1),
        )
        stripely = next(r for r in report["by_psp"] if (r["psp"], r["currency"]) == ("stripely", "USD"))
        self.assertEqual((stripely["net_minor"], stripely["refunds_minor"]), (700, 300))
        self.assertEqual(len(report["by_psp"]), 3)

    def test_day_boundaries_are_utc_and_end_is_included(self) -> None:
        """Midnight belongs to the new day. A range spans whole days."""
        self.entry(T.CHARGE, 1, "USD", "stripely", self.at(9, 23).replace(minute=59))
        self.entry(T.CHARGE, 10, "USD", "stripely", self.at(10, 0).replace(minute=0))
        self.entry(T.CHARGE, 100, "USD", "stripely", self.at(10, 23).replace(minute=59))
        self.entry(T.CHARGE, 1000, "USD", "stripely", self.at(11, 0))

        net = lambda a, b=None: net_report(self.ctx, a, b)["totals"][0]["net_minor"]
        self.assertEqual(net(DAY), 110)
        self.assertEqual(net(DAY, DAY + dt.timedelta(days=1)), 1110)
        self.assertEqual(net(DAY - dt.timedelta(days=1), DAY), 111)

    def test_defaults_to_today(self) -> None:
        """No dates means the clock's day."""
        self.entry(T.CHARGE, 5, "USD", "stripely", self.clock[0])

        self.assertEqual(net_report(self.ctx)["totals"][0]["net_minor"], 5)
        self.assertEqual(net_report(self.ctx)["from"], DAY)

    def test_bad_ranges(self) -> None:
        """Backwards and too long ranges are refused."""
        with self.assertRaises(InvalidRequest):
            net_report(self.ctx, DAY, DAY - dt.timedelta(days=1))

        with self.assertRaises(InvalidRequest):
            net_report(self.ctx, DAY, DAY + dt.timedelta(days=366))

        net_report(self.ctx, DAY, DAY + dt.timedelta(days=365))

    def test_real_flow_matches_the_ledger(self) -> None:
        """Payments and a refund through the services give the expected net."""
        first, _ = self.pay([ok("ch_a")])
        self.pay([ok("ch_b")])
        self.stripely.refund_script.append(RefundResult(O.SUCCEEDED, refund_id="re_1"))
        create_refund(self.ctx, RefundRequest(first["id"], "r", 250))

        usd = net_report(self.ctx, TODAY)["totals"][0]
        self.assertEqual((usd["charges_minor"], usd["refunds_minor"], usd["net_minor"]), (2100, 250, 1850))

    def test_unsettled_money_is_listed_not_counted(self) -> None:
        """An unknown charge is reported beside the totals, not in them."""
        self.pay([out(O.UNKNOWN)] * 3)

        report = net_report(self.ctx, TODAY)

        self.assertEqual(report["totals"], [])
        self.assertEqual(report["unsettled"]["payments_needing_reconciliation"], [{"currency": "USD", "count": 1, "amount_minor": 1050}])
