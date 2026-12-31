"""Tests for PSP seeding, listing and selection."""

from __future__ import annotations

import sqlalchemy as sa

from atlas_voyages.core.psp.seed import KNOWN_PSPS, seed_psps
from atlas_voyages.core.psp.selection import eligible_psps
from atlas_voyages.core.psp.service import list_psps
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.models import (
    PaymentMethodToken,
    Psp,
    PspCurrency,
    PspHealthCheck,
    PspRegion,
)
from atlas_voyages.models.core import soft_delete
from atlas_voyages.models.enums import PspHealthStatus, Region

from .support import GatewayTestCase, ok


class SeedTests(GatewayTestCase):
    """:func:`~atlas_voyages.core.psp.seed.seed_psps`."""

    def test_the_known_psps_exist_with_their_currencies_and_regions(self) -> None:
        """What the vendor contracts say."""
        by_code = {p["code"]: p for p in list_psps(self.ctx)}

        self.assertEqual(by_code["stripely"]["currencies"], ["GBP", "USD"])
        self.assertEqual(by_code["adyenta"]["currencies"], ["EUR", "USD"])
        self.assertEqual(by_code["stripely"]["regions"], ["eu", "us"])
        self.assertEqual([p["code"] for p in list_psps(self.ctx)], ["stripely", "adyenta"])

    def test_seeding_again_changes_nothing(self) -> None:
        """Running it on every start is safe."""
        with unit_of_work() as session:
            self.assertEqual(seed_psps(session), [])

        self.assertEqual(self.count(Psp), len(KNOWN_PSPS))

    def test_operator_changes_survive_a_restart(self) -> None:
        """A disabled PSP and a changed priority are not reset, and a lost currency is restored."""
        with unit_of_work() as session:
            psp = session.scalar(sa.select(Psp).where(Psp.code == "stripely"))
            psp.is_enabled, psp.priority = False, 99
            session.execute(sa.delete(PspCurrency).where(PspCurrency.currency == "GBP"))

        with unit_of_work() as session:
            seed_psps(session)

        stripely = next(p for p in list_psps(self.ctx) if p["code"] == "stripely")
        self.assertEqual((stripely["enabled"], stripely["priority"]), (False, 99))
        self.assertEqual(stripely["currencies"], ["GBP", "USD"])


class ListTests(GatewayTestCase):
    """:func:`~atlas_voyages.core.psp.service.list_psps`."""

    def available(self) -> dict[str, bool]:
        """Return code to ``available``."""
        return {p["code"]: p["available"] for p in list_psps(self.ctx)}

    def test_everything_is_available_at_first(self) -> None:
        """No traffic yet, so no health data and no reason to hold back."""
        listing = list_psps(self.ctx)

        self.assertEqual(self.available(), {"stripely": True, "adyenta": True})
        self.assertTrue(all(p["health"] is None and p["configured"] for p in listing))

    def test_disabled_or_unconfigured_is_not_available(self) -> None:
        """Both conditions switch availability off, for different reasons."""
        with unit_of_work() as session:
            session.scalar(sa.select(Psp).where(Psp.code == "stripely")).is_enabled = False

        ctx = self.ctx.__class__(self.ctx.settings, {"stripely": self.stripely}, now=self.ctx.now)
        by_code = {p["code"]: p for p in list_psps(ctx)}

        self.assertEqual((by_code["stripely"]["enabled"], by_code["stripely"]["available"]), (False, False))
        self.assertEqual((by_code["adyenta"]["configured"], by_code["adyenta"]["available"]), (False, False))

    def test_a_down_psp_is_shown_with_its_health_until_the_window_passes(self) -> None:
        """Down, recently: unavailable. Later: available again."""
        with unit_of_work() as session:
            psp = session.scalar(sa.select(Psp).where(Psp.code == "adyenta"))
            session.add(PspHealthCheck(psp=psp, status=PspHealthStatus.DOWN, latency_ms=None, error_message="refused", checked_at=self.clock[0]))

        listing = {p["code"]: p for p in list_psps(self.ctx)}
        self.assertEqual((listing["adyenta"]["available"], listing["adyenta"]["health"]["status"]), (False, "down"))
        self.assertTrue(listing["stripely"]["available"])

        self.advance(self.ctx.settings.health_window_seconds)
        self.assertTrue(self.available()["adyenta"])
        self.assertEqual(next(p for p in list_psps(self.ctx) if p["code"] == "adyenta")["health"]["status"], "down")


class SelectionTests(GatewayTestCase):
    """:func:`~atlas_voyages.core.psp.selection.eligible_psps`."""

    def eligible(self, **overrides) -> list[str]:
        """Return the codes of the eligible PSPs."""
        args = {"region": Region.US, "currency": "USD", "payment_method_id": self.method_id, **overrides}

        with unit_of_work() as session:
            return [p.code for p in eligible_psps(session, self.ctx, **args)]

    def test_priority_order(self) -> None:
        """Lower priority number first."""
        self.assertEqual(self.eligible(), ["stripely", "adyenta"])

        with unit_of_work() as session:
            session.scalar(sa.select(Psp).where(Psp.code == "adyenta")).priority = 1

        self.assertEqual(self.eligible(), ["adyenta", "stripely"])

    def test_filters(self) -> None:
        """Each rule removes PSPs on its own."""
        self.assertEqual(self.eligible(currency="GBP"), ["stripely"])
        self.assertEqual(self.eligible(currency="EUR"), ["adyenta"])
        self.assertEqual(self.eligible(currency="JPY"), [])
        self.assertEqual(self.eligible(region=Region.EAST_ASIA), [])
        self.assertEqual(self.eligible(payment_method_id=999), [])

    def test_a_region_is_a_real_filter(self) -> None:
        """Dropping one PSP's region removes it for that region only."""
        with unit_of_work() as session:
            session.execute(sa.delete(PspRegion).where(PspRegion.psp_id == session.scalar(sa.select(Psp.id).where(Psp.code == "stripely")), PspRegion.region == Region.EU))

        self.assertEqual(self.eligible(region=Region.EU), ["adyenta"])
        self.assertEqual(self.eligible(region=Region.US), ["stripely", "adyenta"])

    def test_soft_deleted_rows_do_not_count(self) -> None:
        """A deleted token or a deleted PSP is not selectable."""
        with unit_of_work() as session:
            token = session.scalar(
                sa.select(PaymentMethodToken)
                .join(Psp, Psp.id == PaymentMethodToken.psp_id)
                .where(Psp.code == "stripely", PaymentMethodToken.payment_method_id == self.method_id)
            )
            soft_delete(token)

        self.assertEqual(self.eligible(), ["adyenta"])

        with unit_of_work() as session:
            soft_delete(session.scalar(sa.select(Psp).where(Psp.code == "adyenta")))

        self.assertEqual(self.eligible(), [])

    def test_a_recovered_psp_is_selectable_again_after_a_good_answer(self) -> None:
        """The latest check counts: a ``down`` followed by ``up`` is healthy at once."""
        with unit_of_work() as session:
            psp = session.scalar(sa.select(Psp).where(Psp.code == "stripely"))
            session.add(PspHealthCheck(psp=psp, status=PspHealthStatus.DOWN, checked_at=self.clock[0]))

        self.assertEqual(self.eligible(), ["adyenta"])
        self.stripely.script.append(ok())

        with unit_of_work() as session:
            psp = session.scalar(sa.select(Psp).where(Psp.code == "stripely"))
            session.add(PspHealthCheck(psp=psp, status=PspHealthStatus.UP, checked_at=self.clock[0]))

        self.assertEqual(self.eligible(), ["stripely", "adyenta"])
