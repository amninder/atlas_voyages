from __future__ import annotations

from unittest import mock

import sqlalchemy as sa

from atlas_voyages.core.gateway.errors import (
    IdempotencyConflict,
    InvalidRequest,
    NotFound,
    NotRefundable,
    RefundTooLarge,
)
from atlas_voyages.core.payments.service import get_payment
from atlas_voyages.core.refunds import service
from atlas_voyages.core.refunds.service import RefundRequest, create_refund
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import RefundResult
from atlas_voyages.models import PaymentAttempt, Refund
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import RefundStatus

from .support import GatewayTestCase, hard, ok, out


def refunded(reference: str = "re_1") -> RefundResult:
    return RefundResult(O.SUCCEEDED, refund_id=reference)


def refund_out(outcome: O) -> RefundResult:
    return RefundResult(outcome, message=outcome.value)


class RefundTestCase(GatewayTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.payment, _ = self.pay([ok("ch_1")])
        self.keys = 0

    def refund(self, amount: int = 1050, *, script: list | None = None, **overrides):
        self.keys += 1
        self.stripely.refund_script.extend(script if script is not None else [refunded(f"re_{self.keys}")])
        request = RefundRequest(**{
            "payment_id": self.payment["id"], "idempotency_key": f"ref-{self.keys}", "amount_minor": amount,
            **overrides,
        })  # fmt: skip
        return create_refund(self.ctx, request)

    def status(self) -> str:
        return get_payment(self.ctx, self.payment["id"])["status"]


class SuccessTests(RefundTestCase):
    def test_full_refund(self) -> None:
        view, created = self.refund()

        self.assertTrue(created)
        self.assertEqual((view["status"], view["amount_minor"], view["currency"]), ("succeeded", 1050, "USD"))
        self.assertEqual(view["psp_refund_id"], "re_1")
        self.assertEqual(view["payment_id"], self.payment["id"])
        self.assertEqual(self.status(), "refunded")
        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "stripely"), ("refund", -1050, "USD", "stripely")])

    def test_what_is_sent_to_the_vendor(self) -> None:
        self.refund(300)

        self.assertEqual(
            self.stripely.refunds, [{"transaction_id": "ch_1", "amount_minor": 300, "currency": "USD"}]
        )

    def test_partial_refunds_add_up(self) -> None:
        self.refund(400)
        view = get_payment(self.ctx, self.payment["id"])
        self.assertEqual((view["status"], view["refunded_minor"], view["refundable_minor"]), ("partially_refunded", 400, 650))

        self.refund(650)
        view = get_payment(self.ctx, self.payment["id"])
        self.assertEqual((view["status"], view["refunded_minor"], view["refundable_minor"]), ("refunded", 1050, 0))
        self.assertEqual([r["amount_minor"] for r in view["refunds"]], [400, 650])
        self.assertEqual(sum(row[1] for row in self.ledger()), 0)

    def test_a_refund_follows_the_psp_that_took_the_money(self) -> None:
        payment, _ = self.pay([out(O.UNAVAILABLE)], [ok("9001")])
        self.advance(self.ctx.settings.health_window_seconds)
        self.adyenta.refund_script.append(refunded("9002"))

        view, _ = create_refund(self.ctx, RefundRequest(payment["id"], "adyenta-refund", 500))

        self.assertEqual(self.adyenta.refunds[0]["transaction_id"], "9001")
        self.assertEqual(self.ledger()[-1], ("refund", -500, "USD", "adyenta"))
        self.assertEqual(view["psp_refund_id"], "9002")

    def test_reason_is_kept(self) -> None:
        view, _ = self.refund(100, reason="flight cancelled")

        self.assertEqual(view["reason"], "flight cancelled")


class LimitTests(RefundTestCase):
    def test_more_than_is_left(self) -> None:
        for amount in (1051, 5000):
            with self.subTest(amount=amount), self.assertRaises(RefundTooLarge):
                self.refund(amount, script=[])

        self.assertEqual(self.stripely.refunds, [])
        self.assertEqual(self.count(Refund), 0)

    def test_nothing_left_after_a_full_refund(self) -> None:
        self.refund()

        with self.assertRaises(NotRefundable):
            self.refund(1, script=[])

    def test_amount_must_be_above_zero(self) -> None:
        for amount in (0, -5):
            with self.subTest(amount=amount), self.assertRaises(InvalidRequest):
                self.refund(amount, script=[])

    def test_payment_must_have_succeeded(self) -> None:
        failed, _ = self.pay([hard()])
        unknown, _ = self.pay(script_adyenta=[out(O.UNKNOWN)], psp="adyenta")

        for name, payment in {"failed": failed, "needs_reconciliation": unknown}.items():
            with self.subTest(status=name), self.assertRaises(NotRefundable):
                create_refund(self.ctx, RefundRequest(payment["id"], f"k-{name}", 100))

    def test_unknown_payment(self) -> None:
        with self.assertRaises(NotFound):
            create_refund(self.ctx, RefundRequest(999, "k", 100))

    def test_refunds_in_flight_hold_their_amount(self) -> None:
        with unit_of_work() as session:
            attempt = session.scalar(sa.select(PaymentAttempt))
            session.add(Refund(attempt=attempt, idempotency_key="in-flight", status=RefundStatus.PENDING, currency="USD", amount_minor=1000))

        with self.assertRaises(RefundTooLarge):
            self.refund(100, script=[])

        self.refund(50)


class FailureTests(RefundTestCase):
    def test_a_refusal_gives_the_amount_back(self) -> None:
        for outcome in (O.INVALID_REQUEST, O.AUTH_ERROR, O.UNAVAILABLE):
            with self.subTest(outcome=outcome.value):
                view, _ = self.refund(script=[refund_out(outcome)])

                self.assertEqual((view["status"], view["error_message"]), ("failed", outcome.value))

        self.assertEqual(self.status(), "succeeded")
        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "stripely")])
        self.refund()  # the whole amount is still available

    def test_unknown_is_held_and_never_sent_again(self) -> None:
        self.stripely.refund_script.append(refund_out(O.UNKNOWN))
        request = RefundRequest(self.payment["id"], "same", 1050)
        view, _ = create_refund(self.ctx, request)
        again, created = create_refund(self.ctx, request)

        self.assertEqual((view["status"], created), ("unknown", False))
        self.assertEqual(again, view)
        self.assertEqual(len(self.stripely.refunds), 1)
        self.assertEqual(self.ledger(), [("charge", 1050, "USD", "stripely")])

        with self.assertRaises(RefundTooLarge):
            self.refund(1, script=[])

        self.assertEqual(get_payment(self.ctx, self.payment["id"])["refundable_minor"], 0)

    def test_a_crashing_client_is_unknown(self) -> None:
        view, _ = self.refund(script=[RuntimeError("boom")])

        self.assertEqual((view["status"], view["error_message"]), ("unknown", "client error"))

    def test_a_missing_client_fails_the_refund(self) -> None:
        ctx = self.ctx.__class__(self.ctx.settings, {}, now=self.ctx.now)
        view, _ = create_refund(ctx, RefundRequest(self.payment["id"], "k", 100))

        self.assertEqual(view["status"], "failed")

    def test_vendor_success_but_ledger_failure_leaves_a_pending_refund(self) -> None:
        self.stripely.refund_script.append(refunded())

        with mock.patch.object(service, "post_refund", side_effect=RuntimeError("ledger down")), self.assertRaises(RuntimeError):
            create_refund(self.ctx, RefundRequest(self.payment["id"], "k", 1050))

        self.assertEqual(self.query(sa.select(Refund.status))[0][0], RefundStatus.PENDING)
        self.assertEqual(len(self.ledger()), 1)
        self.assertEqual(self.status(), "succeeded")


class IdempotencyTests(RefundTestCase):
    def test_replay_returns_the_same_refund(self) -> None:
        self.stripely.refund_script.append(refunded())
        request = RefundRequest(self.payment["id"], "once", 400)
        first, created = create_refund(self.ctx, request)
        again, created_again = create_refund(self.ctx, request)

        self.assertEqual((created, created_again, again), (True, False, first))
        self.assertEqual(len(self.stripely.refunds), 1)
        self.assertEqual(self.count(Refund), 1)

    def test_same_key_with_other_parameters_is_a_conflict(self) -> None:
        self.stripely.refund_script.append(refunded())
        create_refund(self.ctx, RefundRequest(self.payment["id"], "k", 400))
        other, _ = self.pay([ok()])

        for name, request in {
            "amount": RefundRequest(self.payment["id"], "k", 401),
            "payment": RefundRequest(other["id"], "k", 400),
        }.items():
            with self.subTest(changed=name), self.assertRaises(IdempotencyConflict):
                create_refund(self.ctx, request)

    def test_a_lost_race_returns_the_winner(self) -> None:
        self.stripely.refund_script.append(refunded())
        request = RefundRequest(self.payment["id"], "race", 400)
        winner, _ = create_refund(self.ctx, request)
        real = service._reserve
        calls = []

        def first_loses(req):
            calls.append(1)

            if len(calls) == 1:
                import sqlalchemy.exc as sa_exc

                raise sa_exc.IntegrityError("x", {}, Exception())

            return real(req)

        with mock.patch.object(service, "_reserve", first_loses):
            view, created = create_refund(self.ctx, request)

        self.assertEqual((view, created), (winner, False))
        self.assertEqual(len(self.stripely.refunds), 1)
