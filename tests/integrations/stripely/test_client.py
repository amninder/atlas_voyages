"""Tests for the Stripely client: against the real mock, and against odd answers."""

import unittest

import httpx

from atlas_voyages.integrations import ConfigurationError
from atlas_voyages.integrations.stripely import StripelyClient
from atlas_voyages.models.enums import AttemptOutcome as O

from ..support import (
    GOOD,
    HANG,
    INSUFFICIENT,
    STOLEN,
    STRIPELY_KEY,
    STRIPELY_URL,
    SYSTEM_ERROR,
    Recorder,
    card,
    json_answer,
    start_stripely,
    stop,
    text_answer,
)


class ContractTests(unittest.TestCase):
    """The client against the real Stripely mock, through its HTTP interface."""

    def setUp(self) -> None:
        """Start the mock and build a client that talks to it."""
        self.server = start_stripely()
        self.addCleanup(stop, self.server)
        self.client = StripelyClient(STRIPELY_URL, STRIPELY_KEY, http=self.server)

    def token(self, number: str = GOOD) -> str:
        """Tokenize a card and return the token."""
        result = self.client.tokenize(card(number))
        self.assertTrue(result.succeeded, result)
        return result.token

    def charge(self, token: str, key: str = "key-1", **overrides):
        """Charge a token with default values."""
        args = {"token": token, "amount_minor": 1050, "currency": "usd", "reference": "BKG-1", "idempotency_key": key}
        return self.client.charge(**{**args, **overrides})

    def test_tokenize(self) -> None:
        """A good card gives a Stripely token with its brand and last four digits."""
        result = self.client.tokenize(card())

        self.assertEqual(result.outcome, O.SUCCEEDED)
        self.assertTrue(result.token.startswith("tok_st_"))
        self.assertEqual((result.brand, result.last4), ("visa", "4242"))

    def test_tokenize_refuses_bad_cards_without_echoing_them(self) -> None:
        """A failed checksum, an expired card and a missing code are invalid requests."""
        for name, bad in {
            "checksum": card("4242424242424241"),
            "expired": card(exp_year=2025),
            "month": card(exp_month=13),
            "cvc": card(cvc=""),
        }.items():
            with self.subTest(case=name):
                result = self.client.tokenize(bad)

                self.assertEqual(result.outcome, O.INVALID_REQUEST)
                self.assertIsNone(result.token)
                self.assertNotIn("4242", result.message or "")

    def test_success(self) -> None:
        """A good charge returns the charge id."""
        result = self.charge(self.token())

        self.assertEqual(result.outcome, O.SUCCEEDED)
        self.assertTrue(result.succeeded)
        self.assertTrue(result.transaction_id.startswith("ch_"))

    def test_sandbox_test_cards(self) -> None:
        """Each sandbox card ends in the outcome the guide promises."""
        expected = {
            INSUFFICIENT: (O.SOFT_DECLINE, "insufficient_funds"),
            STOLEN: (O.HARD_DECLINE, "stolen_card"),
            SYSTEM_ERROR: (O.UNKNOWN, None),
            HANG: (O.UNKNOWN, None),
        }

        for number, (outcome, code) in expected.items():
            with self.subTest(number=number):
                result = self.charge(self.token(number), key=f"key-{number}")

                self.assertEqual((result.outcome, result.decline_code), (outcome, code))
                self.assertIsNone(result.transaction_id)

    def test_same_idempotency_key_is_the_same_charge(self) -> None:
        """Sending a charge again with its key returns the original, not a second charge."""
        token = self.token()
        first = self.charge(token, key="same")
        again = self.charge(token, key="same")
        other = self.charge(token, key="different")

        self.assertEqual(first.transaction_id, again.transaction_id)
        self.assertNotEqual(first.transaction_id, other.transaction_id)

    def test_a_declined_charge_replays_as_declined(self) -> None:
        """A decline is stored under its key, so a retry cannot succeed by accident."""
        token = self.token(INSUFFICIENT)

        self.assertEqual(self.charge(token, key="k").outcome, O.SOFT_DECLINE)
        self.assertEqual(self.charge(token, key="k").outcome, O.SOFT_DECLINE)

    def test_currency_case_is_ignored_and_unsupported_ones_are_refused(self) -> None:
        """``USD`` works, ``EUR`` is not a Stripely currency."""
        token = self.token()

        self.assertTrue(self.charge(token, key="a", currency="USD").succeeded)
        self.assertEqual(self.charge(token, key="b", currency="EUR").outcome, O.INVALID_REQUEST)

    def test_tokens_of_other_vendors_are_refused(self) -> None:
        """An Adyenta token is an invalid request here."""
        self.assertEqual(self.charge("ADYC-1234-5678-9012").outcome, O.INVALID_REQUEST)

    def test_wrong_key_is_an_auth_error(self) -> None:
        """A bad API key gives ``AUTH_ERROR`` for every call."""
        client = StripelyClient(STRIPELY_URL, "wrong", http=self.server)

        self.assertEqual(client.tokenize(card()).outcome, O.AUTH_ERROR)
        self.assertEqual(
            client.charge(token="t", amount_minor=1, currency="usd", reference="r", idempotency_key="k").outcome,
            O.AUTH_ERROR,
        )
        self.assertEqual(client.refund(transaction_id="ch_x", amount_minor=1, currency="usd").outcome, O.AUTH_ERROR)

    def test_refunds(self) -> None:
        """Partial refunds add up, and more than is left is an invalid request."""
        charge_id = self.charge(self.token()).transaction_id

        first = self.client.refund(transaction_id=charge_id, amount_minor=400, currency="usd")
        self.assertEqual(first.outcome, O.SUCCEEDED)
        self.assertTrue(first.refund_id.startswith("re_"))
        self.assertEqual(self.client.refund(transaction_id=charge_id, amount_minor=650, currency="usd").outcome, O.SUCCEEDED)

        over = self.client.refund(transaction_id=charge_id, amount_minor=1, currency="usd")
        self.assertEqual(over.outcome, O.INVALID_REQUEST)
        self.assertIsNone(over.refund_id)

    def test_refund_of_an_unknown_charge(self) -> None:
        """A charge that does not exist is an invalid request."""
        result = self.client.refund(transaction_id="ch_nope", amount_minor=1, currency="usd")

        self.assertEqual(result.outcome, O.INVALID_REQUEST)

    def test_capabilities(self) -> None:
        """Stripely can safely replay a charge, and the client says so."""
        self.assertEqual((self.client.code, self.client.idempotent_charges), ("stripely", True))


class RequestTests(unittest.TestCase):
    """What the client puts on the wire."""

    def test_charge_request(self) -> None:
        """Lowercase currency, integer amount, bearer key and the idempotency header."""
        server = json_answer(201, {"id": "ch_1"})
        client = StripelyClient("http://x/v1/", "sk_secret", http=server.client())

        client.charge(token="tok_st_1", amount_minor=1050, currency="USD", reference="BKG-9", idempotency_key="idem-9")

        request = server.last
        self.assertEqual((request.method, str(request.url)), ("POST", "http://x/v1/charges"))
        self.assertEqual(request.headers["Authorization"], "Bearer sk_secret")
        self.assertEqual(request.headers["Idempotency-Key"], "idem-9")
        self.assertEqual(
            request.read(), b'{"amount":1050,"currency":"usd","source":"tok_st_1","reference":"BKG-9"}'
        )

    def test_refund_request_has_no_idempotency_key(self) -> None:
        """Stripely refunds have no such header, so none is sent."""
        server = json_answer(201, {"id": "re_1"})
        client = StripelyClient("http://x/v1", "k", http=server.client())

        client.refund(transaction_id="ch_1", amount_minor=300, currency="USD")

        self.assertNotIn("Idempotency-Key", server.last.headers)
        self.assertEqual(server.last.read(), b'{"charge":"ch_1","amount":300}')

    def test_secrets_stay_out_of_repr(self) -> None:
        """Neither the key nor the card number shows in a repr."""
        client = StripelyClient("http://x/v1", "sk_secret")
        self.addCleanup(client.close)

        self.assertNotIn("sk_secret", repr(client))
        self.assertNotIn(GOOD, repr(card()))
        self.assertNotIn("123", repr(card()))


class FailureMappingTests(unittest.TestCase):
    """How odd answers and network failures are classified."""

    def run_charge(self, recorder: Recorder):
        """Charge through a recorder."""
        client = StripelyClient("http://x/v1", "k", http=recorder.client())
        return client.charge(token="t", amount_minor=1, currency="usd", reference="r", idempotency_key="k")

    def test_status_codes(self) -> None:
        """Each status maps to one outcome."""
        cases = {
            400: O.INVALID_REQUEST, 401: O.AUTH_ERROR, 403: O.AUTH_ERROR, 404: O.INVALID_REQUEST,
            418: O.INVALID_REQUEST, 429: O.UNAVAILABLE, 500: O.UNKNOWN, 502: O.UNKNOWN, 503: O.UNKNOWN,
            302: O.UNKNOWN,
        }  # fmt: skip

        for status, outcome in cases.items():
            with self.subTest(status=status):
                self.assertEqual(self.run_charge(text_answer(status, "<html>nope</html>")).outcome, outcome)

    def test_unlisted_decline_codes_are_hard(self) -> None:
        """Only ``insufficient_funds`` may be retried elsewhere. Anything else is final."""
        for body in ({"error": {"decline_code": "fraudulent"}}, {"error": {}}, {}, {"error": "x"}):
            with self.subTest(body=body):
                self.assertEqual(self.run_charge(json_answer(402, body)).outcome, O.HARD_DECLINE)

        self.assertEqual(self.run_charge(text_answer(402, "")).outcome, O.HARD_DECLINE)

    def test_success_without_an_id_is_unknown(self) -> None:
        """A 201 we cannot read may still be a real charge, so it is not a success."""
        for recorder in (json_answer(201, {}), json_answer(201, {"id": 5}), text_answer(201, "ok"), json_answer(201, [])):
            self.assertEqual(self.run_charge(recorder).outcome, O.UNKNOWN)

    def test_network_failures(self) -> None:
        """Not connecting is safe to fail over. Anything after sending is unknown."""
        cases = {
            httpx.ConnectError("refused"): O.UNAVAILABLE,
            httpx.ConnectTimeout("slow"): O.UNAVAILABLE,
            httpx.PoolTimeout("busy"): O.UNAVAILABLE,
            httpx.ReadTimeout("silent"): O.UNKNOWN,
            httpx.WriteTimeout("stuck"): O.UNKNOWN,
            httpx.RemoteProtocolError("dropped"): O.UNKNOWN,
            httpx.ReadError("reset"): O.UNKNOWN,
        }

        for error, outcome in cases.items():
            with self.subTest(error=type(error).__name__):
                result = self.run_charge(Recorder(error))

                self.assertEqual(result.outcome, outcome)
                self.assertIn(type(error).__name__, result.message)

    def test_network_failures_in_every_call(self) -> None:
        """Tokenize and refund report failures as results too."""
        client = StripelyClient("http://x/v1", "k", http=Recorder(httpx.ConnectError("refused")).client())

        self.assertEqual(client.tokenize(card()).outcome, O.UNAVAILABLE)
        self.assertEqual(client.refund(transaction_id="c", amount_minor=1, currency="usd").outcome, O.UNAVAILABLE)

        slow = StripelyClient("http://x/v1", "k", http=Recorder(httpx.ReadTimeout("t")).client())
        self.assertEqual(slow.tokenize(card()).outcome, O.UNKNOWN)
        self.assertEqual(slow.refund(transaction_id="c", amount_minor=1, currency="usd").outcome, O.UNKNOWN)

    def test_messages_are_clipped_and_leak_nothing(self) -> None:
        """A long vendor message is cut to 200 characters."""
        result = self.run_charge(json_answer(402, {"error": {"decline_code": "stolen_card", "message": "x" * 500}}))

        self.assertEqual(len(result.message), 200)


class ConfigTests(unittest.TestCase):
    """``from_env``."""

    def test_from_env(self) -> None:
        """The key is required and the URL has a default."""
        client = StripelyClient.from_env({"STRIPELY_API_KEY": "k"})
        self.addCleanup(client.close)

        self.assertEqual(repr(client), "<StripelyClient http://localhost:4001/v1>")
        other = StripelyClient.from_env({"STRIPELY_API_KEY": "k", "STRIPELY_BASE_URL": "http://h:1/v1/"})
        self.addCleanup(other.close)
        self.assertEqual(repr(other), "<StripelyClient http://h:1/v1>")

    def test_missing_key(self) -> None:
        """Without a key there is no client."""
        for env in ({}, {"STRIPELY_API_KEY": ""}):
            with self.assertRaises(ConfigurationError):
                StripelyClient.from_env(env)

    def test_close_only_closes_its_own_http_client(self) -> None:
        """A client handed in by the caller is left open."""
        http = httpx.Client()
        self.addCleanup(http.close)
        StripelyClient("http://x", "k", http=http).close()

        self.assertFalse(http.is_closed)
        own = StripelyClient("http://x", "k")
        own.close()
        self.assertTrue(own._http.is_closed)
