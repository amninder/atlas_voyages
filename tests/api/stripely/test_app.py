import unittest

from fastapi.testclient import TestClient

from atlas_voyages.api.stripely.app import create_app
from atlas_voyages.core.stripely.settings import Context, Settings

from ...core.stripely.support import NOW

AUTH = {"Authorization": "Bearer sk_test_atlas_51xK"}
CARD = {"number": "4242424242424242", "exp_month": 8, "exp_year": 2029, "cvc": "123"}
TEST_CARDS = {
    "success": "4242424242424242",
    "insufficient_funds": "4000000000009995",
    "stolen_card": "4000000000009979",
    "api_error": "4000000000000119",
    "hang": "4000000000005900",
}


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.sleeps: list[float] = []
        ctx = Context(Settings(hang_seconds=30.0), now=lambda: NOW, sleep=self.sleeps.append)
        self.client = TestClient(create_app(ctx))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def post(self, path: str, body: dict, headers: dict | None = None):
        return self.client.post(f"/v1{path}", json=body, headers={**AUTH, **(headers or {})})

    def token(self, number: str = CARD["number"]) -> str:
        response = self.post("/tokens", {"card": {**CARD, "number": number}})
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def charge_body(self, source: str, **overrides) -> dict:
        return {"amount": 1050, "currency": "usd", "source": source, "reference": "BKG-448291", **overrides}


class AuthTests(ApiTestCase):
    def test_missing_and_wrong_keys(self) -> None:
        routes = [("post", "/v1/tokens"), ("post", "/v1/charges"), ("get", "/v1/charges/ch_x"), ("post", "/v1/refunds")]

        for method, path in routes:
            for headers in ({}, {"Authorization": "Bearer nope"}):
                with self.subTest(path=path, headers=headers):
                    response = getattr(self.client, method)(path, headers=headers)

                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()["error"]["type"], "authentication_error")

    def test_auth_is_checked_before_the_body(self) -> None:
        response = self.client.post("/v1/tokens", content=b"{not json", headers={"Content-Type": "application/json"})

        self.assertEqual(response.status_code, 401)


class TokenTests(ApiTestCase):
    def test_created(self) -> None:
        response = self.post("/tokens", {"card": CARD})
        body = response.json()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(body), {"id", "object", "brand", "last4", "created"})
        self.assertEqual((body["object"], body["brand"], body["last4"], body["created"]), ("token", "visa", "4242", NOW))
        self.assertRegex(body["id"], r"^tok_st_[A-Za-z0-9]{16}$")

    def test_invalid_cards_give_400_and_never_echo_the_card(self) -> None:
        cases = {
            "letters": {"card": {**CARD, "number": "4242abcd42424242"}},
            "too short": {"card": {**CARD, "number": "4" * 12}},
            "too long": {"card": {**CARD, "number": "4" * 20}},
            "bad checksum": {"card": {**CARD, "number": "4242424242424241"}},
            "expired": {"card": {**CARD, "exp_year": 2026, "exp_month": 7}},
            "month 13": {"card": {**CARD, "exp_month": 13}},
            "string month": {"card": {**CARD, "exp_month": "08"}},
            "missing cvc": {"card": {k: v for k, v in CARD.items() if k != "cvc"}},
            "missing card": {},
        }

        for name, body in cases.items():
            with self.subTest(case=name):
                response = self.post("/tokens", body)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["type"], "invalid_request_error")
                self.assertNotIn("4242", response.text)
                self.assertNotIn("123", response.json()["error"]["message"])

    def test_malformed_json_is_400(self) -> None:
        response = self.client.post(
            "/v1/tokens", content=b"{oops", headers={**AUTH, "Content-Type": "application/json"}
        )

        self.assertEqual(response.status_code, 400)


class ChargeTests(ApiTestCase):
    def test_success_and_retrieve(self) -> None:
        source = self.token()
        response = self.post("/charges", self.charge_body(source))
        body = response.json()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            {k: body[k] for k in ("object", "status", "amount", "currency", "source", "reference", "created")},
            {"object": "charge", "status": "succeeded", "amount": 1050, "currency": "usd",
             "source": source, "reference": "BKG-448291", "created": NOW},
        )
        self.assertRegex(body["id"], r"^ch_[A-Za-z0-9]{16}$")

        fetched = self.client.get(f"/v1/charges/{body['id']}", headers=AUTH)
        self.assertEqual((fetched.status_code, fetched.json()), (200, body))

    def test_sandbox_test_cards(self) -> None:
        expected = {
            "success": (201, None),
            "insufficient_funds": (402, "insufficient_funds"),
            "stolen_card": (402, "stolen_card"),
            "api_error": (500, None),
            "hang": (500, None),
        }

        for name, (status, decline) in expected.items():
            with self.subTest(card=name):
                response = self.post("/charges", self.charge_body(self.token(TEST_CARDS[name])))
                error = response.json().get("error", {})

                self.assertEqual(response.status_code, status)

                if status == 402:
                    self.assertEqual(
                        (error["type"], error["code"], error["decline_code"]),
                        ("card_error", "card_declined", decline),
                    )
                elif status == 500:
                    self.assertEqual(error["type"], "api_error")

        self.assertEqual(self.sleeps, [30.0])

    def test_any_other_card_succeeds(self) -> None:
        response = self.post("/charges", self.charge_body(self.token("5555555555554444")))

        self.assertEqual(response.status_code, 201)

    def test_idempotency_key_replays_the_original(self) -> None:
        source = self.token()
        first = self.post("/charges", self.charge_body(source), {"Idempotency-Key": "k-1"})
        second = self.post("/charges", self.charge_body(source), {"Idempotency-Key": "k-1"})

        self.assertEqual((first.status_code, second.status_code), (201, 201))
        self.assertEqual(first.json(), second.json())

    def test_declines_replay_too(self) -> None:
        source = self.token(TEST_CARDS["insufficient_funds"])
        first = self.post("/charges", self.charge_body(source), {"Idempotency-Key": "k-2"})
        second = self.post("/charges", self.charge_body(source), {"Idempotency-Key": "k-2"})

        self.assertEqual((first.status_code, second.status_code), (402, 402))
        self.assertEqual(first.json(), second.json())

    def test_invalid_requests(self) -> None:
        source = self.token()
        cases = {
            "float amount": self.charge_body(source, amount=10.5),
            "string amount": self.charge_body(source, amount="1050"),
            "bool amount": self.charge_body(source, amount=True),
            "zero amount": self.charge_body(source, amount=0),
            "unsupported currency": self.charge_body(source, currency="eur"),
            "unknown token": self.charge_body("tok_st_doesnotexist"),
            "adyenta token": self.charge_body("ADYC-8841-2296-0034"),
            "missing reference": {k: v for k, v in self.charge_body(source).items() if k != "reference"},
        }

        for name, body in cases.items():
            with self.subTest(case=name):
                response = self.post("/charges", body)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["type"], "invalid_request_error")

    def test_gbp_is_supported(self) -> None:
        response = self.post("/charges", self.charge_body(self.token(), currency="gbp"))

        self.assertEqual((response.status_code, response.json()["currency"]), (201, "gbp"))

    def test_unknown_charge_is_404(self) -> None:
        response = self.client.get("/v1/charges/ch_missing", headers=AUTH)

        self.assertEqual(response.status_code, 404)


class RefundTests(ApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.charge_id = self.post("/charges", self.charge_body(self.token())).json()["id"]

    def test_full_and_partial(self) -> None:
        full = self.post("/refunds", {"charge": self.charge_id})

        self.assertEqual(full.status_code, 201)
        self.assertEqual(
            {k: full.json()[k] for k in ("object", "charge", "status", "amount", "created")},
            {"object": "refund", "charge": self.charge_id, "status": "succeeded", "amount": 1050, "created": NOW},
        )
        self.assertRegex(full.json()["id"], r"^re_[A-Za-z0-9]{16}$")

    def test_partial_then_over_refund(self) -> None:
        self.assertEqual(self.post("/refunds", {"charge": self.charge_id, "amount": 1000}).status_code, 201)

        response = self.post("/refunds", {"charge": self.charge_id, "amount": 51})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["type"], "invalid_request_error")

    def test_invalid_requests(self) -> None:
        for name, body in {
            "unknown charge": {"charge": "ch_missing"},
            "zero amount": {"charge": self.charge_id, "amount": 0},
            "float amount": {"charge": self.charge_id, "amount": 1.5},
            "missing charge": {},
        }.items():
            with self.subTest(case=name):
                self.assertEqual(self.post("/refunds", body).status_code, 400)


class OpenApiDocumentTests(ApiTestCase):
    def test_paths(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]

        self.assertEqual(
            set(paths),
            {"/v1/tokens", "/v1/charges", "/v1/charges/{charge_id}", "/v1/refunds"},
        )
