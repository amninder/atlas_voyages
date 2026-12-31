"""End-to-end tests of the gateway API against the real Stripely and Adyenta mocks.

All three apps run in memory in one process. Nothing is faked except the network
failure scenarios, which point a vendor client at a connection that always fails.
"""

from __future__ import annotations

import datetime as dt
import itertools
import unittest

import httpx
from fastapi.testclient import TestClient

from atlas_voyages.api.gateway.app import create_app
from atlas_voyages.core.gateway.settings import Context, Settings
from atlas_voyages.integrations.adyenta import AdyentaClient
from atlas_voyages.integrations.stripely import StripelyClient

from ...integrations.support import (
    ADYENTA_PASSWORD,
    ADYENTA_URL,
    ADYENTA_USER,
    STRIPELY_KEY,
    STRIPELY_URL,
    start_adyenta,
    start_stripely,
    stop,
)

KEY = "gateway-test-key"
AUTH = {"Authorization": f"Bearer {KEY}"}
GOOD, INSUFFICIENT, STOLEN, SYSTEM_ERROR, HANG, BAD_LUHN = (
    "4242424242424242", "4000000000009995", "4000000000009979",
    "4000000000000119", "4000000000005900", "4242424242424241",
)  # fmt: skip


def refuse_to_connect(request: httpx.Request) -> httpx.Response:
    """A transport that behaves like a vendor that is down."""
    raise httpx.ConnectError("refused", request=request)


class ApiTestCase(unittest.TestCase):
    """Starts both vendor mocks and the gateway, and gives helpers to call it."""

    def setUp(self) -> None:
        """Start everything in memory."""
        stripely_server, adyenta_server = start_stripely(), start_adyenta()
        self.addCleanup(stop, stripely_server)
        self.addCleanup(stop, adyenta_server)
        self.stripely = StripelyClient(STRIPELY_URL, STRIPELY_KEY, http=stripely_server)
        self.adyenta = AdyentaClient(ADYENTA_URL, ADYENTA_USER, ADYENTA_PASSWORD, http=adyenta_server)
        ctx = Context(Settings(api_key=KEY), {"stripely": self.stripely, "adyenta": self.adyenta})
        self.client = TestClient(create_app(ctx))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.keys = itertools.count(1)

    def post(self, path: str, body: dict, key: str | None = None, headers: dict | None = None):
        """POST JSON with the API key and a fresh idempotency key."""
        all_headers = {**AUTH, "Idempotency-Key": key or f"key-{next(self.keys)}", **(headers or {})}
        return self.client.post(f"/v1{path}", json=body, headers=all_headers)

    def get(self, path: str):
        """GET with the API key."""
        return self.client.get(f"/v1{path}", headers=AUTH)

    def card(self, number: str = GOOD, **overrides) -> dict:
        """Return a ``POST /payment-methods`` body."""
        return {"card": {"number": number, "exp_month": 8, "exp_year": 2029, "cvc": "123", **overrides}}

    def method(self, number: str = GOOD) -> int:
        """Save a card and return its id."""
        response = self.post("/payment-methods", self.card(number))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def payment_body(self, method_id: int, **overrides) -> dict:
        """Return a ``POST /payments`` body for 10.50 USD in the US."""
        return {
            "payment_method_id": method_id, "amount_minor": 1050, "currency": "USD", "region": "us",
            "merchant_reference": "BKG-448291", **overrides,
        }  # fmt: skip

    def pay(self, number: str = GOOD, **overrides) -> dict:
        """Save a card, charge it and return the payment."""
        response = self.post("/payments", self.payment_body(self.method(number), **overrides))
        self.assertIn(response.status_code, (200, 201), response.text)
        return response.json()


class AuthAndValidationTests(ApiTestCase):
    """Who may call, and what is accepted."""

    def test_health_needs_no_key(self) -> None:
        """Liveness is open."""
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_every_route_needs_the_key(self) -> None:
        """No key, a malformed header and a wrong key are all 401 with the error shape."""
        routes = [("get", "/v1/psps"), ("post", "/v1/payment-methods"), ("post", "/v1/payments"),
                  ("get", "/v1/payments/1"), ("post", "/v1/payments/1/refunds")]  # fmt: skip

        for method, path in routes:
            for headers in ({}, {"Authorization": KEY}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer "}):
                with self.subTest(path=path, headers=headers):
                    response = getattr(self.client, method)(path, headers=headers)

                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()["error"]["code"], "authentication_required")

    def test_the_key_is_checked_before_the_body_is_read(self) -> None:
        """An unauthenticated caller learns nothing about validation."""
        response = self.client.post("/v1/payments", json={"nonsense": 1})

        self.assertEqual(response.status_code, 401)

    def test_validation_errors_name_fields_and_never_echo_values(self) -> None:
        """A bad card gives a 422 that holds neither the number nor the code."""
        bodies = [
            {"card": {"number": 4242424242424242, "exp_month": 8, "exp_year": 2029, "cvc": 987}},
            {"card": {"number": "4242424242424242", "exp_month": 13, "exp_year": 2029, "cvc": "987"}},
            {"card": {"number": "4242424242424242", "exp_month": 8, "exp_year": 2029, "cvc": "987", "extra": 1}},
        ]

        for body in bodies:
            with self.subTest(body=list(body["card"])):
                response = self.post("/payment-methods", body)

                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["error"]["code"], "invalid_request")
                self.assertNotIn("4242", response.text)
                self.assertNotIn("987", response.text)
                self.assertIn("body.card", response.json()["error"]["message"])

    def test_payment_validation(self) -> None:
        """Wrong types, missing fields, unknown fields and bad values are all refused."""
        method = self.method()
        base = self.payment_body(method)
        bad = {
            "amount as text": {**base, "amount_minor": "1050"},
            "amount as float": {**base, "amount_minor": 10.5},
            "zero amount": {**base, "amount_minor": 0},
            "negative amount": {**base, "amount_minor": -1},
            "bad currency": {**base, "currency": "US"},
            "unknown region": {**base, "region": "mars"},
            "empty reference": {**base, "merchant_reference": ""},
            "misspelled field": {**base, "amount_minr": 1},
            "missing method": {k: v for k, v in base.items() if k != "payment_method_id"},
            "bad deadline": {**base, "expires_at": "tomorrow-ish"},
        }

        for name, body in bad.items():
            with self.subTest(case=name):
                response = self.post("/payments", body)

                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["error"]["code"], "invalid_request")

    def test_the_idempotency_key_is_required_and_checked(self) -> None:
        """Missing, empty, too long and badly spelled keys are refused."""
        body = self.payment_body(self.method())

        for name, headers in {
            "missing": {**AUTH},
            "empty": {**AUTH, "Idempotency-Key": ""},
            "too long": {**AUTH, "Idempotency-Key": "k" * 65},
            "bad characters": {**AUTH, "Idempotency-Key": "has space"},
        }.items():
            with self.subTest(case=name):
                response = self.client.post("/v1/payments", json=body, headers=headers)

                self.assertEqual(response.status_code, 422)
                self.assertIn("Idempotency-Key", response.json()["error"]["message"].replace("idempotency-key", "Idempotency-Key"))

    def test_deadlines_in_the_past_or_too_far_are_refused(self) -> None:
        """``expires_at`` must be in the near future."""
        method = self.method()
        now = dt.datetime.now(dt.UTC)

        for name, when in {"past": now - dt.timedelta(minutes=1), "far": now + dt.timedelta(hours=5)}.items():
            with self.subTest(case=name):
                response = self.post("/payments", self.payment_body(method, expires_at=when.isoformat()))

                self.assertEqual(response.status_code, 422)
                self.assertIn("expires_at", response.json()["error"]["message"])


class PspTests(ApiTestCase):
    """``GET /v1/psps``."""

    def test_both_vendors_are_listed_and_available(self) -> None:
        """Code, priority, currencies, regions and availability."""
        psps = self.get("/psps").json()

        self.assertEqual([p["code"] for p in psps], ["stripely", "adyenta"])
        self.assertEqual([p["available"] for p in psps], [True, True])
        self.assertEqual(psps[0]["currencies"], ["GBP", "USD"])
        self.assertEqual(psps[1]["regions"], ["eu", "us"])
        self.assertIsNone(psps[0]["health"])

    def test_health_shows_after_traffic(self) -> None:
        """A payment leaves a health check behind."""
        self.pay()
        stripely = self.get("/psps").json()[0]

        self.assertEqual(stripely["health"]["status"], "up")
        self.assertIsNotNone(stripely["health"]["checked_at"])


class PaymentMethodTests(ApiTestCase):
    """``POST /v1/payment-methods``."""

    def test_saved_at_both_vendors_without_the_card(self) -> None:
        """The answer has the safe fields and the per-PSP result only."""
        response = self.post("/payment-methods", self.card(cvc="987"))
        body = response.json()

        self.assertEqual(response.status_code, 201)
        self.assertEqual((body["brand"], body["last4"], body["exp_month"], body["exp_year"]), ("visa", "4242", 8, 2029))
        self.assertEqual(body["psps"], {"stripely": "succeeded", "adyenta": "succeeded"})
        self.assertNotIn(GOOD, response.text)
        self.assertNotIn("987", response.text)

    def test_a_card_that_fails_the_luhn_check_is_rejected(self) -> None:
        """Both vendors refuse it, so it is a 422 ``card_rejected``."""
        response = self.post("/payment-methods", self.card(BAD_LUHN))

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "card_rejected")
        self.assertNotIn("4242424242424241", response.text)

    def test_vendors_down_is_a_bad_gateway(self) -> None:
        """If no vendor can be reached, nothing is saved and the answer is 502."""
        for client in (self.stripely, self.adyenta):
            client._http = httpx.Client(transport=httpx.MockTransport(refuse_to_connect))

        response = self.post("/payment-methods", self.card())

        self.assertEqual((response.status_code, response.json()["error"]["code"]), (502, "upstream_unavailable"))


class PaymentTests(ApiTestCase):
    """``POST /v1/payments`` and ``GET /v1/payments/{id}`` with the real vendors."""

    def test_a_good_card_is_charged_at_the_first_vendor(self) -> None:
        """201, succeeded, one attempt at Stripely with its charge id."""
        payment = self.pay()

        self.assertEqual(payment["status"], "succeeded")
        self.assertEqual([(a["psp"], a["outcome"]) for a in payment["attempts"]], [("stripely", "succeeded")])
        self.assertTrue(payment["attempts"][0]["psp_transaction_id"].startswith("ch_"))
        self.assertEqual((payment["amount_minor"], payment["currency"], payment["region"]), (1050, "USD", "us"))
        self.assertEqual((payment["refunded_minor"], payment["refundable_minor"]), (0, 1050))

    def test_create_returns_201_then_replay_returns_200_with_the_same_body(self) -> None:
        """A retry never charges again."""
        body = self.payment_body(self.method())
        first = self.post("/payments", body, key="once")
        again = self.post("/payments", body, key="once")

        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json(), again.json())
        self.assertEqual(len(again.json()["attempts"]), 1)

    def test_the_same_key_with_other_parameters_is_a_409(self) -> None:
        """Reusing a key for a different payment is refused."""
        method = self.method()
        self.post("/payments", self.payment_body(method), key="k")
        response = self.post("/payments", self.payment_body(method, amount_minor=2000), key="k")

        self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "idempotency_key_reused"))

    def test_get_returns_what_create_returned(self) -> None:
        """A stored payment can be read back. An unknown id is 404."""
        payment = self.pay()

        self.assertEqual(self.get(f"/payments/{payment['id']}").json(), payment)
        missing = self.get("/payments/999")
        self.assertEqual((missing.status_code, missing.json()["error"]["code"]), (404, "not_found"))

    def test_sandbox_test_cards_end_as_the_guide_says(self) -> None:
        """Each card, through the whole gateway."""
        cases = {
            INSUFFICIENT: ("failed", [("stripely", "soft_decline"), ("adyenta", "soft_decline")]),
            STOLEN: ("failed", [("stripely", "hard_decline")]),
            SYSTEM_ERROR: ("needs_reconciliation", [("stripely", "unknown")]),
            HANG: ("needs_reconciliation", [("stripely", "unknown")]),
        }

        for number, (status, attempts) in cases.items():
            with self.subTest(card=number):
                payment = self.pay(number)

                self.assertEqual(payment["status"], status)
                self.assertEqual([(a["psp"], a["outcome"]) for a in payment["attempts"]], attempts)

    def test_insufficient_funds_shows_both_declines(self) -> None:
        """The vendor's decline codes are passed through."""
        codes = [a["decline_code"] for a in self.pay(INSUFFICIENT)["attempts"]]

        self.assertEqual(codes, ["insufficient_funds", "51"])

    def test_unknown_outcomes_are_not_failed_over(self) -> None:
        """The system-error card stops at Stripely: Adyenta is never asked."""
        payment = self.pay(SYSTEM_ERROR)

        self.assertEqual([a["psp"] for a in payment["attempts"]], ["stripely"])

    def test_the_caller_can_name_the_vendor(self) -> None:
        """Adyenta is used, and only Adyenta."""
        payment = self.pay(psp="adyenta")

        self.assertEqual([a["psp"] for a in payment["attempts"]], ["adyenta"])
        self.assertEqual(payment["requested_psp"], "adyenta")
        self.assertRegex(payment["attempts"][0]["psp_transaction_id"], r"^\d{16}$")

    def test_currency_decides_the_vendor(self) -> None:
        """GBP only Stripely, EUR only Adyenta."""
        self.assertEqual([a["psp"] for a in self.pay(currency="gbp")["attempts"]], ["stripely"])
        self.assertEqual([a["psp"] for a in self.pay(currency="EUR", region="eu")["attempts"]], ["adyenta"])

    def test_no_vendor_for_the_request_is_a_409(self) -> None:
        """East Asia has no vendor yet, JPY is supported by nobody."""
        method = self.method()

        for overrides in ({"region": "east_asia"}, {"currency": "JPY"}):
            with self.subTest(overrides=overrides):
                response = self.post("/payments", self.payment_body(method, **overrides))

                self.assertEqual((response.status_code, response.json()["error"]["code"]), (409, "no_eligible_psp"))

    def test_unknown_card_and_unknown_vendor(self) -> None:
        """404 for a card that does not exist, 422 for a vendor that does not."""
        self.assertEqual(self.post("/payments", self.payment_body(999)).status_code, 404)
        self.assertEqual(self.post("/payments", self.payment_body(self.method(), psp="paypal")).status_code, 422)

    def test_no_card_data_in_any_answer(self) -> None:
        """Nothing returned by the payment endpoints holds the card."""
        payment = self.client.get(f"/v1/payments/{self.pay()['id']}", headers=AUTH)

        self.assertNotIn(GOOD, payment.text)


class FailoverTests(ApiTestCase):
    """What happens when a vendor is really down."""

    def kill_stripely(self) -> None:
        """Make every call to Stripely fail to connect, after the card is saved."""
        self.stripely._http = httpx.Client(transport=httpx.MockTransport(refuse_to_connect))

    def test_a_dead_vendor_fails_over_and_the_payment_still_succeeds(self) -> None:
        """Stripely is tried and unavailable, Adyenta takes the money."""
        method = self.method()
        self.kill_stripely()
        response = self.post("/payments", self.payment_body(method))
        payment = response.json()

        self.assertEqual((response.status_code, payment["status"]), (201, "succeeded"))
        self.assertEqual([(a["psp"], a["outcome"]) for a in payment["attempts"]], [("stripely", "unavailable"), ("adyenta", "succeeded")])

    def test_the_gateway_learns_the_vendor_is_down(self) -> None:
        """It shows in the PSP list, and the next payment does not even try it."""
        method = self.method()
        self.kill_stripely()
        self.post("/payments", self.payment_body(method))
        stripely = self.get("/psps").json()[0]

        self.assertEqual((stripely["available"], stripely["health"]["status"]), (False, "down"))

        second = self.post("/payments", self.payment_body(method)).json()
        self.assertEqual([a["psp"] for a in second["attempts"]], ["adyenta"])

    def test_naming_a_vendor_that_is_down_is_a_409_unless_fallback_is_allowed(self) -> None:
        """The engineer's choice is respected, or the error says why not."""
        method = self.method()
        self.kill_stripely()
        self.post("/payments", self.payment_body(method))  # teaches the gateway that Stripely is down

        refused = self.post("/payments", self.payment_body(method, psp="stripely"))
        allowed = self.post("/payments", self.payment_body(method, psp="stripely", allow_fallback=True))

        self.assertEqual((refused.status_code, refused.json()["error"]["code"]), (409, "psp_unavailable"))
        self.assertEqual((allowed.status_code, allowed.json()["attempts"][0]["psp"]), (201, "adyenta"))


class RefundTests(ApiTestCase):
    """``POST /v1/payments/{id}/refunds``."""

    def test_partial_then_full_refund(self) -> None:
        """Statuses and amounts follow, and the payment shows the refunds."""
        payment = self.pay()
        path = f"/payments/{payment['id']}/refunds"

        first = self.post(path, {"amount_minor": 400, "reason": "one bag lost"})
        self.assertEqual(first.status_code, 201)
        self.assertEqual((first.json()["status"], first.json()["amount_minor"], first.json()["reason"]), ("succeeded", 400, "one bag lost"))
        self.assertTrue(first.json()["psp_refund_id"].startswith("re_"))
        self.assertEqual(self.get(f"/payments/{payment['id']}").json()["status"], "partially_refunded")

        self.assertEqual(self.post(path, {"amount_minor": 650}).status_code, 201)
        final = self.get(f"/payments/{payment['id']}").json()
        self.assertEqual((final["status"], final["refunded_minor"], final["refundable_minor"]), ("refunded", 1050, 0))
        self.assertEqual(len(final["refunds"]), 2)

    def test_refund_through_adyenta(self) -> None:
        """The refund follows the vendor that took the money."""
        payment = self.pay(psp="adyenta")
        refund = self.post(f"/payments/{payment['id']}/refunds", {"amount_minor": 1050}).json()

        self.assertEqual(refund["status"], "succeeded")
        self.assertRegex(refund["psp_refund_id"], r"^\d{16}$")
        self.assertNotEqual(refund["psp_refund_id"], payment["attempts"][0]["psp_transaction_id"])

    def test_replay_and_conflict(self) -> None:
        """200 with the same refund for a repeat, 409 for a changed amount."""
        path = f"/payments/{self.pay()['id']}/refunds"
        first = self.post(path, {"amount_minor": 300}, key="r1")
        again = self.post(path, {"amount_minor": 300}, key="r1")
        changed = self.post(path, {"amount_minor": 301}, key="r1")

        self.assertEqual((first.status_code, again.status_code, changed.status_code), (201, 200, 409))
        self.assertEqual(first.json(), again.json())
        self.assertEqual(changed.json()["error"]["code"], "idempotency_key_reused")

    def test_more_than_is_left_is_a_422(self) -> None:
        """The error code says so, and nothing is refunded."""
        payment = self.pay()
        path = f"/payments/{payment['id']}/refunds"

        response = self.post(path, {"amount_minor": 1051})

        self.assertEqual((response.status_code, response.json()["error"]["code"]), (422, "refund_exceeds_remaining"))
        self.assertEqual(self.get(f"/payments/{payment['id']}").json()["refunds"], [])

    def test_invalid_refund_bodies(self) -> None:
        """No amount, zero, text, and the default-to-full habit of other APIs are all refused."""
        path = f"/payments/{self.pay()['id']}/refunds"

        for name, body in {"empty": {}, "zero": {"amount_minor": 0}, "text": {"amount_minor": "5"}, "unknown field": {"amount_minor": 5, "full": True}}.items():
            with self.subTest(case=name):
                self.assertEqual(self.post(path, body).status_code, 422)

    def test_payments_that_cannot_be_refunded(self) -> None:
        """A failed payment and a missing payment."""
        failed = self.pay(STOLEN)

        refused = self.post(f"/payments/{failed['id']}/refunds", {"amount_minor": 100})
        self.assertEqual((refused.status_code, refused.json()["error"]["code"]), (409, "payment_not_refundable"))
        self.assertEqual(self.post("/payments/999/refunds", {"amount_minor": 100}).status_code, 404)

    def test_the_vendor_refusing_a_refund_is_recorded_and_frees_the_amount(self) -> None:
        """If the vendor says the refund is invalid, it is ``failed`` and can be tried again."""
        payment = self.pay()
        original = self.stripely.refund
        self.stripely.refund = lambda **kw: original(**{**kw, "transaction_id": "ch_does_not_exist"})
        path = f"/payments/{payment['id']}/refunds"

        failed = self.post(path, {"amount_minor": 1050}).json()
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["error_message"])

        self.stripely.refund = original
        self.assertEqual(self.post(path, {"amount_minor": 1050}).json()["status"], "succeeded")


class ReportTests(ApiTestCase):
    """``GET /v1/reports/net``."""

    def test_net_after_payments_and_a_refund(self) -> None:
        """The report adds up what the API did, per vendor."""
        first = self.pay()
        self.pay(psp="adyenta")
        self.pay(SYSTEM_ERROR)
        self.post(f"/payments/{first['id']}/refunds", {"amount_minor": 400})

        report = self.get("/reports/net").json()
        usd = report["totals"][0]

        self.assertEqual((usd["currency"], usd["charges_minor"], usd["refunds_minor"], usd["net_minor"]), ("USD", 2100, 400, 1700))
        self.assertEqual({r["psp"]: r["net_minor"] for r in report["by_psp"]}, {"stripely": 650, "adyenta": 1050})
        self.assertEqual(report["unsettled"]["payments_needing_reconciliation"], [{"currency": "USD", "count": 1, "amount_minor": 1050}])
        self.assertEqual(report["from"], report["to"])

    def test_dates_and_errors(self) -> None:
        """Past days are empty, bad dates and backwards ranges are 422, and a key is needed."""
        self.pay()

        self.assertEqual(self.get("/reports/net?from=2020-01-01&to=2020-01-31").json()["totals"], [])
        self.assertEqual(self.get("/reports/net?from=nope").status_code, 422)
        self.assertEqual(self.get("/reports/net?from=2020-02-01&to=2020-01-01").status_code, 422)
        self.assertEqual(self.client.get("/v1/reports/net").status_code, 401)
