"""Tests for ``atlas_voyages.core.payments.service``."""

from __future__ import annotations

import datetime as dt
from unittest import mock

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.core.gateway.errors import (
    IdempotencyConflict,
    InvalidRequest,
    NoEligiblePsp,
    NotFound,
    PspUnavailable,
)
from atlas_voyages.core.payments import service
from atlas_voyages.core.payments.service import create_payment, get_payment
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.models import Payment, PaymentAttempt, Psp, PspHealthCheck
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import PspHealthStatus, Region

from .support import START, GatewayTestCase, hard, ok, out, soft


def outcomes(view: dict) -> list[tuple[str, str | None]]:
    """Return ``(psp, outcome)`` of each attempt in a payment view."""
    return [(a["psp"], a["outcome"]) for a in view["attempts"]]


class HappyPathTests(GatewayTestCase):
    """A payment that works first time."""

    def test_first_psp_by_priority_takes_it(self) -> None:
        """Stripely (priority 10) is tried first and Adyenta is never called."""
        view, created = self.pay([ok("ch_9")])

        self.assertTrue(created)
        self.assertEqual(view["status"], "succeeded")
        self.assertEqual(outcomes(view), [("stripely", "succeeded")])
        self.assertEqual(view["attempts"][0]["psp_transaction_id"], "ch_9")
        self.assertEqual(self.adyenta.charges, [])

    def test_what_is_sent_to_the_vendor(self) -> None:
        """The token, amount, uppercase currency, reference and a per-attempt key."""
        view, _ = self.pay([ok()])

        call = self.stripely.charges[0]
        self.assertEqual(
            (call["amount_minor"], call["currency"], call["reference"]), (1050, "USD", "BKG-1")
        )
        self.assertRegex(call["token"], r"^tok-stripely-")
        self.assertEqual(call["idempotency_key"], f"gw-{view['id']}-1")

    def test_view_fields(self) -> None:
        """The view has what Atlas needs and no card data."""
        view, _ = self.pay([ok()], currency="usd")

        self.assertEqual(
            (view["amount_minor"], view["currency"], view["region"], view["merchant_reference"]),
            (1050, "USD", "us", "BKG-1"),
        )
        self.assertEqual((view["refunded_minor"], view["refundable_minor"]), (0, 1050))
        self.assertEqual(view["deadline_at"], START + dt.timedelta(seconds=300))
        self.assertNotIn("4242", repr(view))
        self.assertNotIn("987", repr(view))

    def test_charge_is_posted_to_the_ledger_with_the_payment(self) -> None:
        """One positive entry, at the PSP that took the money."""
        self.pay([ok()])

        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "stripely")])

    def test_get_payment(self) -> None:
        """A saved payment can be read back. An unknown id is not found."""
        view, _ = self.pay([ok()])

        self.assertEqual(get_payment(self.ctx, view["id"]), view)

        with self.assertRaises(NotFound):
            get_payment(self.ctx, 999)


class FailoverTests(GatewayTestCase):
    """What happens when the first PSP does not take the payment."""

    def test_soft_decline_fails_over_and_the_second_succeeds(self) -> None:
        """Two attempts are recorded. Only the successful one reaches the ledger."""
        view, _ = self.pay([soft()], [ok("2001")])

        self.assertEqual(view["status"], "succeeded")
        self.assertEqual(outcomes(view), [("stripely", "soft_decline"), ("adyenta", "succeeded")])
        self.assertEqual(view["attempts"][0]["decline_code"], "insufficient_funds")
        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "adyenta")])

    def test_the_second_attempt_has_its_own_key_and_token(self) -> None:
        """Each PSP gets its own token and a different attempt key."""
        self.pay([soft()], [ok()])

        self.assertRegex(self.adyenta.charges[0]["token"], r"^tok-adyenta-")
        self.assertNotEqual(self.stripely.charges[0]["idempotency_key"], self.adyenta.charges[0]["idempotency_key"])

    def test_vendor_failures_that_are_safe_fail_over(self) -> None:
        """Unavailable, invalid request and auth error all move on to the next PSP."""
        for outcome in (O.UNAVAILABLE, O.INVALID_REQUEST, O.AUTH_ERROR):
            with self.subTest(outcome=outcome.value):
                self.advance(self.ctx.settings.health_window_seconds)  # a down PSP is skipped until then
                view, _ = self.pay([out(outcome)], [ok()])

                self.assertEqual(view["status"], "succeeded")
                self.assertEqual([a["psp"] for a in view["attempts"]], ["stripely", "adyenta"])
                self.assertEqual(view["attempts"][0]["outcome"], outcome.value)

    def test_hard_decline_stops_everything(self) -> None:
        """A stolen card is never tried at the second PSP, and nothing is posted."""
        view, _ = self.pay([hard()])

        self.assertEqual(view["status"], "failed")
        self.assertEqual(outcomes(view), [("stripely", "hard_decline")])
        self.assertEqual(self.adyenta.charges, [])
        self.assertEqual(self.ledger(), [])

    def test_declines_everywhere_end_failed_with_each_psp_tried_once(self) -> None:
        """Every PSP is tried exactly once, then the payment fails."""
        view, _ = self.pay([soft()], [soft()])

        self.assertEqual(view["status"], "failed")
        self.assertEqual(len(self.stripely.charges) + len(self.adyenta.charges), 2)
        self.assertEqual(self.ledger(), [])

    def test_a_vendor_without_a_client_is_skipped(self) -> None:
        """A PSP with no configured client counts as unavailable."""
        ctx = self.ctx.__class__(self.ctx.settings, {"adyenta": self.adyenta}, now=self.ctx.now)
        self.adyenta.script.append(ok())
        view, _ = create_payment(ctx, self.request())

        self.assertEqual(outcomes(view), [("stripely", "unavailable"), ("adyenta", "succeeded")])
        self.assertIn("No client", view["attempts"][0]["error_message"])


class UnknownOutcomeTests(GatewayTestCase):
    """The dangerous case: the vendor may have taken the money."""

    def test_unknown_at_a_vendor_without_idempotency_is_never_retried(self) -> None:
        """Adyenta is called once, the payment waits for reconciliation, nothing is posted."""
        view, _ = self.pay(script_adyenta=[out(O.UNKNOWN)], psp="adyenta")

        self.assertEqual(view["status"], "needs_reconciliation")
        self.assertEqual(len(self.adyenta.charges), 1)
        self.assertEqual(self.stripely.charges, [])
        self.assertEqual(self.ledger(), [])

    def test_unknown_is_not_failed_over(self) -> None:
        """Even though Adyenta is available, an unknown Stripely charge is not moved there."""
        view, _ = self.pay([out(O.UNKNOWN)] * 3)

        self.assertEqual(view["status"], "needs_reconciliation")
        self.assertEqual(self.adyenta.charges, [])

    def test_idempotent_vendor_is_replayed_with_the_same_key(self) -> None:
        """An unknown answer is retried with the identical key and can still succeed."""
        view, _ = self.pay([out(O.UNKNOWN), ok("ch_late")])

        self.assertEqual(view["status"], "succeeded")
        self.assertEqual(len(view["attempts"]), 1)
        self.assertEqual(view["attempts"][0]["psp_transaction_id"], "ch_late")
        self.assertEqual(len(self.stripely.charges), 2)
        self.assertEqual(self.stripely.charges[0], self.stripely.charges[1])
        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "stripely")])

    def test_replays_are_limited(self) -> None:
        """One call plus ``unknown_replays`` replays, then reconciliation."""
        view, _ = self.pay([out(O.UNKNOWN)] * 3)

        self.assertEqual(view["status"], "needs_reconciliation")
        self.assertEqual(len(self.stripely.charges), 1 + self.ctx.settings.unknown_replays)

    def test_no_replay_after_the_deadline(self) -> None:
        """If the deadline passes while the vendor is slow, the call is not sent again."""
        self.stripely.on_charge = lambda _: self.advance(400)
        view, _ = self.pay([out(O.UNKNOWN)])

        self.assertEqual(view["status"], "needs_reconciliation")
        self.assertEqual(len(self.stripely.charges), 1)

    def test_a_client_that_crashes_is_unknown_not_a_failover(self) -> None:
        """An exception from a client may hide a charge, so it is treated like unknown."""
        view, _ = self.pay(script_adyenta=[RuntimeError("boom")], psp="adyenta")

        self.assertEqual(view["status"], "needs_reconciliation")
        self.assertEqual(view["attempts"][0]["error_message"], "client error")
        self.assertEqual(self.stripely.charges, [])


class DeadlineTests(GatewayTestCase):
    """Failover only happens before the fare expires."""

    def test_default_deadline_is_five_minutes(self) -> None:
        """Without ``expires_at`` the window is the configured default."""
        view, _ = self.pay([ok()])

        self.assertEqual(view["deadline_at"] - START, dt.timedelta(minutes=5))

    def test_caller_deadline_is_used(self) -> None:
        """``expires_at`` becomes the deadline."""
        deadline = START + dt.timedelta(seconds=90)
        view, _ = self.pay([ok()], expires_at=deadline)

        self.assertEqual(view["deadline_at"], deadline)

    def test_naive_deadlines_are_read_as_utc(self) -> None:
        """A timestamp without a zone is taken as UTC."""
        view, _ = self.pay([ok()], expires_at=(START + dt.timedelta(seconds=60)).replace(tzinfo=None))

        self.assertEqual(view["deadline_at"], START + dt.timedelta(seconds=60))

    def test_bad_deadlines_are_refused_and_nothing_is_saved(self) -> None:
        """In the past, now, or beyond the maximum window."""
        for name, deadline in {
            "past": START - dt.timedelta(seconds=1),
            "now": START,
            "too far": START + dt.timedelta(seconds=3601),
        }.items():
            with self.subTest(case=name), self.assertRaises(InvalidRequest):
                create_payment(self.ctx, self.request(expires_at=deadline))

        self.assertEqual(self.count(Payment), 0)

    def test_failover_stops_at_the_deadline(self) -> None:
        """If the first PSP is slow and the fare expires, the second is not tried."""
        self.stripely.on_charge = lambda _: self.advance(120)
        view, _ = self.pay([soft()], [], expires_at=START + dt.timedelta(seconds=60))

        self.assertEqual(view["status"], "expired")
        self.assertEqual(outcomes(view), [("stripely", "soft_decline")])
        self.assertEqual(self.adyenta.charges, [])
        self.assertEqual(self.ledger(), [])

    def test_failover_works_when_there_is_time(self) -> None:
        """The same slow PSP, with room before the deadline, still fails over."""
        self.stripely.on_charge = lambda _: self.advance(30)
        view, _ = self.pay([soft()], [ok()], expires_at=START + dt.timedelta(seconds=60))

        self.assertEqual(view["status"], "succeeded")


class RoutingTests(GatewayTestCase):
    """Which PSPs are allowed to take a payment."""

    def test_region_and_currency_decide(self) -> None:
        """GBP only goes to Stripely, EUR only to Adyenta."""
        gbp, _ = self.pay([ok()], currency="GBP")
        eur, _ = self.pay(script_adyenta=[ok()], currency="EUR", region=Region.EU)

        self.assertEqual([a["psp"] for a in gbp["attempts"]], ["stripely"])
        self.assertEqual([a["psp"] for a in eur["attempts"]], ["adyenta"])

    def test_no_psp_for_a_currency_or_region_is_refused_and_nothing_is_saved(self) -> None:
        """JPY, and East Asia (no vendor yet), have no eligible PSP."""
        for overrides in ({"currency": "JPY"}, {"region": Region.EAST_ASIA}):
            with self.subTest(overrides=overrides), self.assertRaises(NoEligiblePsp):
                create_payment(self.ctx, self.request(**overrides))

        self.assertEqual(self.count(Payment), 0)

    def test_a_disabled_psp_gets_no_traffic(self) -> None:
        """Switching Stripely off sends everything to Adyenta."""
        with unit_of_work() as session:
            session.scalar(sa.select(Psp).where(Psp.code == "stripely")).is_enabled = False

        view, _ = self.pay(script_adyenta=[ok()])

        self.assertEqual([a["psp"] for a in view["attempts"]], ["adyenta"])
        self.assertEqual(self.stripely.charges, [])

    def test_a_psp_without_a_token_for_the_card_is_skipped(self) -> None:
        """A card tokenized at only one PSP cannot fail over."""
        self.adyenta.token_outcome = O.UNAVAILABLE
        from atlas_voyages.core.payment_methods.service import create_payment_method

        from .support import CARD

        solo = create_payment_method(self.ctx, CARD)
        view, _ = self.pay([soft()], payment_method_id=solo["id"])

        self.assertEqual(view["status"], "failed")
        self.assertEqual([a["psp"] for a in view["attempts"]], ["stripely"])

    def test_unknown_payment_method(self) -> None:
        """A card that does not exist is not found."""
        with self.assertRaises(NotFound):
            create_payment(self.ctx, self.request(payment_method_id=999))


class NamedPspTests(GatewayTestCase):
    """The engineer chooses the PSP."""

    def test_the_named_psp_goes_first(self) -> None:
        """Adyenta is used although Stripely has the better priority."""
        view, _ = self.pay(script_adyenta=[ok()], psp="adyenta")

        self.assertEqual([a["psp"] for a in view["attempts"]], ["adyenta"])
        self.assertEqual(view["requested_psp"], "adyenta")
        self.assertEqual(self.stripely.charges, [])

    def test_without_fallback_the_named_psp_is_the_only_one(self) -> None:
        """A decline at the named PSP is final: no other PSP is tried."""
        view, _ = self.pay(script_adyenta=[soft()], psp="adyenta")

        self.assertEqual(view["status"], "failed")
        self.assertEqual(self.stripely.charges, [])

    def test_with_fallback_the_others_follow(self) -> None:
        """The named PSP first, then the rest by priority."""
        view, _ = self.pay([ok()], [soft()], psp="adyenta", allow_fallback=True)

        self.assertEqual(outcomes(view), [("adyenta", "soft_decline"), ("stripely", "succeeded")])

    def test_named_psp_that_is_down_is_refused_without_fallback(self) -> None:
        """Nothing is saved and nothing is charged."""
        self.pay(script_adyenta=[out(O.UNAVAILABLE)], psp="adyenta")
        before = self.count(Payment)

        with self.assertRaises(PspUnavailable):
            create_payment(self.ctx, self.request(psp="adyenta"))

        self.assertEqual(self.count(Payment), before)

    def test_named_psp_that_is_down_falls_back_when_allowed(self) -> None:
        """With ``allow_fallback`` the other PSP takes it."""
        self.pay(script_adyenta=[out(O.UNAVAILABLE)], psp="adyenta", allow_fallback=True)
        view, _ = self.pay([ok()], psp="adyenta", allow_fallback=True)

        self.assertEqual([a["psp"] for a in view["attempts"]], ["stripely"])

    def test_unknown_psp_code(self) -> None:
        """A PSP that does not exist is an invalid request."""
        with self.assertRaises(InvalidRequest):
            create_payment(self.ctx, self.request(psp="paypal"))


class HealthTests(GatewayTestCase):
    """What traffic teaches the gateway about a PSP."""

    def health(self) -> list[tuple[str, str]]:
        """Return ``(psp, status)`` of every health check, in order."""
        rows = self.query(
            sa.select(Psp.code, PspHealthCheck.status).join(Psp, Psp.id == PspHealthCheck.psp_id).order_by(PspHealthCheck.id)
        )
        return [(r[0], r[1].value) for r in rows]

    def test_every_answer_is_a_health_check(self) -> None:
        """Declines say the vendor is up. Unavailable says down. Unknown says degraded."""
        self.pay([out(O.UNAVAILABLE)], [soft()])
        self.advance(self.ctx.settings.health_window_seconds)
        self.pay([out(O.UNKNOWN)] * 3)

        self.assertEqual(
            self.health(),
            [("stripely", "down"), ("adyenta", "up")] + [("stripely", "degraded")],
        )

    def test_a_down_psp_is_skipped_until_the_window_passes(self) -> None:
        """Recently down: no traffic. After the window it is tried again."""
        self.pay([out(O.UNAVAILABLE)], [ok()])

        again, _ = self.pay(script_adyenta=[ok()])
        self.assertEqual([a["psp"] for a in again["attempts"]], ["adyenta"])

        self.advance(self.ctx.settings.health_window_seconds)
        later, _ = self.pay([ok()])
        self.assertEqual([a["psp"] for a in later["attempts"]], ["stripely"])

    def test_latency_is_recorded(self) -> None:
        """The check carries how long the call took."""
        ticks = iter([10.0, 10.25] * 5)
        ctx = self.ctx.__class__(self.ctx.settings, self.ctx.clients, now=self.ctx.now, monotonic=lambda: next(ticks))
        self.stripely.script.append(ok())
        create_payment(ctx, self.request())

        self.assertEqual(self.query(sa.select(PspHealthCheck.latency_ms))[0][0], 250)


class IdempotencyTests(GatewayTestCase):
    """A repeated key never charges twice."""

    def test_replay_returns_the_same_payment_and_calls_no_vendor(self) -> None:
        """The second request is answered from the database."""
        request = self.request()
        self.stripely.script.append(ok())
        first, created = create_payment(self.ctx, request)
        calls = len(self.stripely.charges)
        again, created_again = create_payment(self.ctx, request)

        self.assertEqual((created, created_again), (True, False))
        self.assertEqual(first, again)
        self.assertEqual(len(self.stripely.charges), calls)
        self.assertEqual((self.count(Payment), self.count(PaymentAttempt)), (1, 1))

    def test_replay_of_a_failed_payment_does_not_try_again(self) -> None:
        """A payment that failed stays failed under the same key."""
        request = self.request()
        self.stripely.script.append(hard())
        create_payment(self.ctx, request)
        view, created = create_payment(self.ctx, request)

        self.assertEqual((view["status"], created), ("failed", False))
        self.assertEqual(len(self.stripely.charges), 1)

    def test_replay_of_an_unknown_payment_does_not_charge_again(self) -> None:
        """A payment waiting for reconciliation is not retried by a retrying client."""
        request = self.request(psp="adyenta")
        self.adyenta.script.append(out(O.UNKNOWN))
        create_payment(self.ctx, request)
        view, created = create_payment(self.ctx, request)

        self.assertEqual((view["status"], created), ("needs_reconciliation", False))
        self.assertEqual(len(self.adyenta.charges), 1)

    def test_same_key_with_other_parameters_is_a_conflict(self) -> None:
        """Each changed parameter is caught."""
        self.stripely.script.append(ok())
        base = self.request()
        create_payment(self.ctx, base)
        changes = {
            "amount": {"amount_minor": 1051}, "currency": {"currency": "GBP"}, "reference": {"merchant_reference": "X"},
            "region": {"region": Region.EU}, "psp": {"psp": "adyenta"}, "fallback": {"allow_fallback": True},
        }  # fmt: skip

        for name, change in changes.items():
            with self.subTest(changed=name), self.assertRaises(IdempotencyConflict):
                create_payment(self.ctx, self.request(**{**vars(base), **change}))

    def test_expires_at_may_differ_on_a_retry(self) -> None:
        """A retry a few seconds later has another deadline, which is not a conflict."""
        self.stripely.script.append(ok())
        base = self.request(expires_at=START + dt.timedelta(seconds=60))
        create_payment(self.ctx, base)

        _, created = create_payment(self.ctx, self.request(**{**vars(base), "expires_at": START + dt.timedelta(seconds=90)}))

        self.assertFalse(created)

    def test_a_key_is_never_reused_after_a_soft_delete(self) -> None:
        """A deleted payment still owns its key, so a retry cannot charge a second time."""
        request = self.request()
        self.stripely.script.append(ok())
        view, _ = create_payment(self.ctx, request)

        from atlas_voyages.models.core import soft_delete

        with unit_of_work() as session:
            soft_delete(session.get(Payment, view["id"]))

        with self.assertRaises(IdempotencyConflict):
            create_payment(self.ctx, request)

    def test_a_lost_race_returns_the_winner(self) -> None:
        """If another request commits the key first, the loser gets the winner's payment."""
        request = self.request()
        self.stripely.script.append(ok())
        winner, _ = create_payment(self.ctx, request)
        real = service._find_by_key
        calls = []

        def first_miss(session, key):
            calls.append(key)
            return None if len(calls) == 1 else real(session, key)

        with mock.patch.object(service, "_find_by_key", first_miss):
            view, created = create_payment(self.ctx, request)

        self.assertEqual((view, created), (winner, False))
        self.assertEqual(len(self.stripely.charges), 1)

    def test_an_integrity_error_that_is_not_a_race_is_not_hidden(self) -> None:
        """If the second look fails too, the error is raised."""
        with mock.patch.object(service, "_open", side_effect=sa_exc.IntegrityError("x", {}, Exception())), self.assertRaises(sa_exc.IntegrityError):
            create_payment(self.ctx, self.request())


class DurabilityTests(GatewayTestCase):
    """The attempt exists before the vendor is called."""

    def test_attempt_is_saved_before_the_call_and_has_no_outcome_yet(self) -> None:
        """While the call is in flight there is a committed attempt with its key and no outcome."""
        seen = []

        def inspect(call):
            rows = self.query(sa.select(PaymentAttempt.idempotency_key, PaymentAttempt.outcome))
            seen.append((rows[0][0], rows[0][1], call["idempotency_key"]))

        self.stripely.on_charge = inspect
        self.pay([ok()])

        key, outcome, sent_key = seen[0]
        self.assertEqual((key, outcome), (sent_key, None))

    def test_no_transaction_is_open_during_the_call(self) -> None:
        """The vendor is called with the session released, so slow vendors hold no locks."""
        from atlas_voyages.models.core import db_session

        states = []
        self.stripely.on_charge = lambda _: states.append(db_session.registry.has())
        self.pay([ok()])

        self.assertEqual(states, [False])

    def test_payment_status_and_ledger_commit_together(self) -> None:
        """If posting to the ledger fails, the payment is not marked succeeded."""
        self.stripely.script.append(ok())

        with mock.patch.object(service, "post_charge", side_effect=RuntimeError("ledger down")), self.assertRaises(RuntimeError):
            create_payment(self.ctx, self.request())

        rows = self.query(sa.select(Payment.status))
        self.assertEqual([r[0].value for r in rows], ["pending"])
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.query(sa.select(PaymentAttempt.outcome))[0][0], None)

    def test_health_checks_are_seen_as_statuses(self) -> None:
        """Sanity check of the enum used in the health tests."""
        self.assertEqual(PspHealthStatus.DOWN.value, "down")
