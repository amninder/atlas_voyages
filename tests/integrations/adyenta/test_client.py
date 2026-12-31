"""Tests for the Adyenta client: against the real mock, and against odd answers."""

import unittest

import httpx

from atlas_voyages.integrations import ConfigurationError
from atlas_voyages.integrations.adyenta import AdyentaClient
from atlas_voyages.integrations.adyenta.client import format_amount
from atlas_voyages.models.enums import AttemptOutcome as O

from ..support import (
    ADYENTA_PASSWORD,
    ADYENTA_URL,
    ADYENTA_USER,
    GOOD,
    HANG,
    INSUFFICIENT,
    STOLEN,
    SYSTEM_ERROR,
    Recorder,
    card,
    fault,
    soap_answer,
    start_adyenta,
    stop,
    text_answer,
)

CHARGED = (
    "<pay:AuthoriseAndCaptureResponse><pay:pspReference>8816281234567890</pay:pspReference>"
    "<pay:resultCode>AUTHORISED</pay:resultCode></pay:AuthoriseAndCaptureResponse>"
)


def refused(code: str, reason: str = "Nope") -> str:
    """Return a ``REFUSED`` charge response body."""
    return (
        "<pay:AuthoriseAndCaptureResponse><pay:pspReference>111</pay:pspReference>"
        f"<pay:resultCode>REFUSED</pay:resultCode><pay:refusalCode>{code}</pay:refusalCode>"
        f"<pay:refusalReason>{reason}</pay:refusalReason></pay:AuthoriseAndCaptureResponse>"
    )


class ContractTests(unittest.TestCase):
    """The client against the real Adyenta mock, through its SOAP interface."""

    def setUp(self) -> None:
        """Start the mock and build a client that talks to it."""
        self.server = start_adyenta()
        self.addCleanup(stop, self.server)
        self.client = AdyentaClient(ADYENTA_URL, ADYENTA_USER, ADYENTA_PASSWORD, http=self.server)

    def token(self, number: str = GOOD) -> str:
        """Tokenize a card and return the token."""
        result = self.client.tokenize(card(number))
        self.assertTrue(result.succeeded, result)
        return result.token

    def charge(self, token: str, key: str = "key-1", **overrides):
        """Charge a token with default values."""
        args = {"token": token, "amount_minor": 1050, "currency": "EUR", "reference": "BKG-1", "idempotency_key": key}
        return self.client.charge(**{**args, **overrides})

    def test_tokenize(self) -> None:
        """A good card gives an Adyenta token. Brand and last4 are worked out locally."""
        result = self.client.tokenize(card())

        self.assertEqual(result.outcome, O.SUCCEEDED)
        self.assertRegex(result.token, r"^ADYC-\d{4}-\d{4}-\d{4}$")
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
        """A good charge returns the 16-digit ``pspReference``."""
        result = self.charge(self.token())

        self.assertEqual(result.outcome, O.SUCCEEDED)
        self.assertRegex(result.transaction_id, r"^\d{16}$")

    def test_sandbox_test_cards(self) -> None:
        """Refusals are declines with a reference. System errors and hangs are unknown."""
        expected = {
            INSUFFICIENT: (O.SOFT_DECLINE, "51", True),
            STOLEN: (O.HARD_DECLINE, "43", True),
            SYSTEM_ERROR: (O.UNKNOWN, None, False),
            HANG: (O.UNKNOWN, None, False),
        }

        for number, (outcome, code, has_reference) in expected.items():
            with self.subTest(number=number):
                result = self.charge(self.token(number))

                self.assertEqual((result.outcome, result.decline_code), (outcome, code))
                self.assertEqual(result.transaction_id is not None, has_reference)

    def test_refusal_keeps_the_vendors_reason(self) -> None:
        """The refusal text is passed on."""
        self.assertEqual(self.charge(self.token(INSUFFICIENT)).message, "Not enough balance")

    def test_there_is_no_idempotency(self) -> None:
        """The same charge sent twice is two transactions, whatever the key."""
        token = self.token()
        first = self.charge(token, key="same")
        again = self.charge(token, key="same")

        self.assertTrue(first.succeeded and again.succeeded)
        self.assertNotEqual(first.transaction_id, again.transaction_id)
        self.assertFalse(self.client.idempotent_charges)

    def test_invalid_requests(self) -> None:
        """Another vendor's token and an unsupported currency are invalid requests."""
        token = self.token()

        self.assertEqual(self.charge("tok_st_abc").outcome, O.INVALID_REQUEST)
        self.assertEqual(self.charge(token, currency="GBP").outcome, O.INVALID_REQUEST)
        self.assertTrue(self.charge(token, currency="eur").succeeded)

    def test_wrong_credentials_are_an_auth_error(self) -> None:
        """A bad password gives ``AUTH_ERROR`` for every call."""
        client = AdyentaClient(ADYENTA_URL, ADYENTA_USER, "wrong", http=self.server)

        self.assertEqual(client.tokenize(card()).outcome, O.AUTH_ERROR)
        self.assertEqual(
            client.charge(token="t", amount_minor=1, currency="EUR", reference="r", idempotency_key="k").outcome,
            O.AUTH_ERROR,
        )
        self.assertEqual(client.refund(transaction_id="1", amount_minor=1, currency="EUR").outcome, O.AUTH_ERROR)

    def test_refunds(self) -> None:
        """A refund has its own new reference. More than is left is an invalid request."""
        charge = self.charge(self.token())

        first = self.client.refund(transaction_id=charge.transaction_id, amount_minor=400, currency="EUR")
        self.assertEqual(first.outcome, O.SUCCEEDED)
        self.assertRegex(first.refund_id, r"^\d{16}$")
        self.assertNotEqual(first.refund_id, charge.transaction_id)
        self.assertTrue(self.client.refund(transaction_id=charge.transaction_id, amount_minor=650, currency="EUR").succeeded)

        over = self.client.refund(transaction_id=charge.transaction_id, amount_minor=1, currency="EUR")
        self.assertEqual(over.outcome, O.INVALID_REQUEST)

    def test_refund_of_an_unknown_reference_or_wrong_currency(self) -> None:
        """Both are invalid requests."""
        charge = self.charge(self.token())

        self.assertEqual(self.client.refund(transaction_id="0000000000000000", amount_minor=1, currency="EUR").outcome, O.INVALID_REQUEST)
        self.assertEqual(self.client.refund(transaction_id=charge.transaction_id, amount_minor=1, currency="USD").outcome, O.INVALID_REQUEST)


class RequestTests(unittest.TestCase):
    """What the client puts on the wire."""

    def client(self, recorder: Recorder) -> AdyentaClient:
        """Build a client on a recorder."""
        return AdyentaClient("http://x/soap", "user<&>", "pa&ss", "Merchant", http=recorder.client())

    def test_format_amount(self) -> None:
        """Minor units become major-unit decimal strings."""
        cases = {1: "0.01", 99: "0.99", 100: "1.00", 1050: "10.50", 12345678: "123456.78"}

        for minor, text in cases.items():
            with self.subTest(minor=minor):
                self.assertEqual(format_amount(minor), text)

    def test_charge_request(self) -> None:
        """Decimal amount, uppercase currency, SOAPAction, header credentials and merchant account."""
        recorder = soap_answer(200, CHARGED)

        self.client(recorder).charge(
            token="ADYC-1-2-3", amount_minor=1050, currency="eur", reference="BKG-9", idempotency_key="ignored"
        )

        request, body = recorder.last, recorder.last.read().decode()
        self.assertEqual((request.method, str(request.url)), ("POST", "http://x/soap"))
        self.assertEqual(request.headers["SOAPAction"], '"AuthoriseAndCapture"')
        self.assertTrue(request.headers["Content-Type"].startswith("text/xml"))
        self.assertIn("<pay:Username>user&lt;&amp;&gt;</pay:Username>", body)
        self.assertIn("<pay:Password>pa&amp;ss</pay:Password>", body)
        self.assertIn("<pay:merchantAccount>Merchant</pay:merchantAccount>", body)
        self.assertIn("<pay:amount><pay:value>10.50</pay:value><pay:currency>EUR</pay:currency></pay:amount>", body)
        self.assertIn("<pay:cardToken>ADYC-1-2-3</pay:cardToken>", body)
        self.assertNotIn("ignored", body)

    def test_values_cannot_inject_markup(self) -> None:
        """A reference with XML in it is escaped, not interpreted."""
        recorder = soap_answer(200, CHARGED)

        self.client(recorder).charge(
            token="t", amount_minor=1, currency="EUR", reference="</pay:merchantReference><pay:x/>", idempotency_key="k"
        )

        body = recorder.last.read().decode()
        self.assertNotIn("<pay:x/>", body)
        self.assertIn("&lt;/pay:merchantReference&gt;", body)

    def test_refund_request(self) -> None:
        """The refund names the original reference and always sends an amount."""
        recorder = soap_answer(200, "<pay:RefundTransactionResponse><pay:pspReference>9</pay:pspReference><pay:resultCode>REFUNDED</pay:resultCode></pay:RefundTransactionResponse>")

        result = self.client(recorder).refund(transaction_id="881628", amount_minor=300, currency="usd")

        body = recorder.last.read().decode()
        self.assertEqual(recorder.last.headers["SOAPAction"], '"RefundTransaction"')
        self.assertIn("<pay:originalPspReference>881628</pay:originalPspReference>", body)
        self.assertIn("<pay:value>3.00</pay:value><pay:currency>USD</pay:currency>", body)
        self.assertEqual(result.refund_id, "9")

    def test_tokenize_request_pads_the_month(self) -> None:
        """The month is two digits."""
        recorder = soap_answer(200, "<pay:CreateCardTokenResponse><pay:cardToken>ADYC-1-2-3</pay:cardToken></pay:CreateCardTokenResponse>")

        self.client(recorder).tokenize(card(exp_month=8))

        self.assertIn("<pay:expiryMonth>08</pay:expiryMonth><pay:expiryYear>2029</pay:expiryYear>", recorder.last.read().decode())

    def test_secrets_stay_out_of_repr(self) -> None:
        """Neither the password nor the user name shows in a repr."""
        text = repr(self.client(soap_answer(200, CHARGED)))

        self.assertNotIn("pa&ss", text)
        self.assertNotIn("user", text)


class FailureMappingTests(unittest.TestCase):
    """How odd answers and network failures are classified."""

    def run_charge(self, recorder: Recorder):
        """Charge through a recorder."""
        client = AdyentaClient("http://x/soap", "u", "p", http=recorder.client())
        return client.charge(token="t", amount_minor=1, currency="EUR", reference="r", idempotency_key="k")

    def test_faults(self) -> None:
        """Each fault code has its outcome. An unlisted one is unknown."""
        cases = {
            "[010] Authentication failure.": O.AUTH_ERROR,
            "[702] Request validation failed: nope": O.INVALID_REQUEST,
            "[905] Internal error \u2014 transaction may not have been processed": O.UNKNOWN,
            "[999] Something new": O.UNKNOWN,
            "no code at all": O.UNKNOWN,
            "": O.UNKNOWN,
        }

        for text, outcome in cases.items():
            with self.subTest(fault=text):
                self.assertEqual(self.run_charge(soap_answer(500, fault(text))).outcome, outcome)

    def test_refusal_codes(self) -> None:
        """Codes 51 and 05 are soft. 43 and anything unlisted are hard."""
        cases = {"51": O.SOFT_DECLINE, "05": O.SOFT_DECLINE, "43": O.HARD_DECLINE, "99": O.HARD_DECLINE, "": O.HARD_DECLINE}

        for code, outcome in cases.items():
            with self.subTest(code=code):
                result = self.run_charge(soap_answer(200, refused(code)))

                self.assertEqual(result.outcome, outcome)
                self.assertEqual(result.transaction_id, "111")

    def test_unreadable_answers_are_judged_by_status(self) -> None:
        """A non-SOAP answer says nothing about the charge, except for clear client errors."""
        cases = {
            200: O.UNKNOWN, 302: O.UNKNOWN, 400: O.INVALID_REQUEST, 401: O.AUTH_ERROR, 403: O.AUTH_ERROR,
            429: O.UNAVAILABLE, 500: O.UNKNOWN, 502: O.UNKNOWN, 503: O.UNKNOWN,
        }  # fmt: skip

        for status, outcome in cases.items():
            with self.subTest(status=status):
                self.assertEqual(self.run_charge(text_answer(status, "<html>gateway</html>")).outcome, outcome)

    def test_a_charge_we_cannot_confirm_is_not_a_success(self) -> None:
        """Authorised without a reference, or another element, is unknown."""
        bodies = [
            "<pay:AuthoriseAndCaptureResponse><pay:resultCode>AUTHORISED</pay:resultCode></pay:AuthoriseAndCaptureResponse>",
            "<pay:AuthoriseAndCaptureResponse><pay:pspReference>1</pay:pspReference><pay:resultCode>PENDING</pay:resultCode></pay:AuthoriseAndCaptureResponse>",
            "<pay:SomethingElse/>",
        ]

        for body in bodies:
            with self.subTest(body=body[:50]):
                self.assertEqual(self.run_charge(soap_answer(200, body)).outcome, O.UNKNOWN)

    def test_dangerous_xml_in_an_answer_is_unknown(self) -> None:
        """A DTD or entity bomb from the network is refused, not expanded."""
        bomb = (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>&b;</soap:Body></soap:Envelope>'
        )

        self.assertEqual(self.run_charge(text_answer(200, bomb)).outcome, O.UNKNOWN)
        self.assertEqual(self.run_charge(text_answer(200, "")).outcome, O.UNKNOWN)

    def test_network_failures(self) -> None:
        """Not connecting is safe to fail over. Anything after sending is unknown."""
        cases = {
            httpx.ConnectError("refused"): O.UNAVAILABLE,
            httpx.ConnectTimeout("slow"): O.UNAVAILABLE,
            httpx.ReadTimeout("silent"): O.UNKNOWN,
            httpx.RemoteProtocolError("dropped"): O.UNKNOWN,
        }

        for error, outcome in cases.items():
            with self.subTest(error=type(error).__name__):
                self.assertEqual(self.run_charge(Recorder(error)).outcome, outcome)

    def test_network_failures_in_every_call(self) -> None:
        """Tokenize and refund report failures as results too."""
        client = AdyentaClient("http://x/soap", "u", "p", http=Recorder(httpx.ConnectError("refused")).client())

        self.assertEqual(client.tokenize(card()).outcome, O.UNAVAILABLE)
        self.assertEqual(client.refund(transaction_id="1", amount_minor=1, currency="EUR").outcome, O.UNAVAILABLE)

    def test_refund_answers(self) -> None:
        """A refund needs ``REFUNDED`` and a reference. A fault maps like a charge fault."""
        client = lambda r: AdyentaClient("http://x/soap", "u", "p", http=r.client())
        no_ref = soap_answer(200, "<pay:RefundTransactionResponse><pay:resultCode>REFUNDED</pay:resultCode></pay:RefundTransactionResponse>")
        invalid = soap_answer(500, fault("[702] Request validation failed: refund is more than the remaining refundable amount"))

        self.assertEqual(client(no_ref).refund(transaction_id="1", amount_minor=1, currency="EUR").outcome, O.UNKNOWN)
        self.assertEqual(client(invalid).refund(transaction_id="1", amount_minor=1, currency="EUR").outcome, O.INVALID_REQUEST)

    def test_token_without_a_token_is_unknown(self) -> None:
        """A token answer with no token is not a success."""
        client = AdyentaClient("http://x/soap", "u", "p", http=soap_answer(200, "<pay:CreateCardTokenResponse/>").client())

        self.assertEqual(client.tokenize(card()).outcome, O.UNKNOWN)


class ConfigTests(unittest.TestCase):
    """``from_env``."""

    def test_from_env(self) -> None:
        """The URL and merchant account have defaults. Credentials are required."""
        client = AdyentaClient.from_env({"ADYENTA_USERNAME": "u", "ADYENTA_PASSWORD": "p"})
        self.addCleanup(client.close)

        self.assertEqual(repr(client), "<AdyentaClient http://localhost:4002/soap/Payment/v12>")

    def test_missing_credentials(self) -> None:
        """Without both there is no client, and the message names the setting."""
        for env, name in (({}, "ADYENTA_USERNAME"), ({"ADYENTA_USERNAME": "u"}, "ADYENTA_PASSWORD")):
            with self.subTest(env=env), self.assertRaisesRegex(ConfigurationError, name):
                AdyentaClient.from_env(env)
