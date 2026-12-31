import re
import unittest
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient

from atlas_voyages.api.adyenta.app import create_app
from atlas_voyages.core.adyenta.settings import Context, Settings

from ...core.adyenta.support import NOW

PATH = "/soap/Payment/v12"
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
PAY = "http://payment.adyenta.com/v12"
CARDS = {
    "success": "4242424242424242",
    "insufficient": "4000000000009995",
    "stolen": "4000000000009979",
    "error": "4000000000000119",
    "hang": "4000000000005900",
}


def envelope(body: str, user: str = "AtlasVoyages_TEST", password: str = "sandbox-secret", header: bool = True) -> str:
    security = (
        f"<soap:Header><pay:Security><pay:Username>{user}</pay:Username>"
        f"<pay:Password>{password}</pay:Password></pay:Security></soap:Header>"
        if header
        else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP}" xmlns:pay="{PAY}">{security}<soap:Body>{body}</soap:Body></soap:Envelope>'
    )


def create_token_body(number: str = CARDS["success"], month: str = "08", year: str = "2029") -> str:
    return (
        "<pay:CreateCardTokenRequest><pay:merchantAccount>AtlasVoyages</pay:merchantAccount><pay:card>"
        f"<pay:number>{number}</pay:number><pay:expiryMonth>{month}</pay:expiryMonth>"
        f"<pay:expiryYear>{year}</pay:expiryYear><pay:cvc>123</pay:cvc></pay:card></pay:CreateCardTokenRequest>"
    )


def charge_body(token: str, value: str = "10.50", currency: str = "EUR", reference: str = "BKG-448291") -> str:
    return (
        "<pay:AuthoriseAndCaptureRequest><pay:merchantAccount>AtlasVoyages</pay:merchantAccount>"
        f"<pay:merchantReference>{reference}</pay:merchantReference><pay:amount><pay:value>{value}</pay:value>"
        f"<pay:currency>{currency}</pay:currency></pay:amount><pay:cardToken>{token}</pay:cardToken>"
        "</pay:AuthoriseAndCaptureRequest>"
    )


def refund_body(reference: str, value: str = "10.50", currency: str = "EUR") -> str:
    return (
        "<pay:RefundTransactionRequest><pay:merchantAccount>AtlasVoyages</pay:merchantAccount>"
        f"<pay:originalPspReference>{reference}</pay:originalPspReference><pay:amount><pay:value>{value}</pay:value>"
        f"<pay:currency>{currency}</pay:currency></pay:amount></pay:RefundTransactionRequest>"
    )


def status_body(reference: str) -> str:
    return f"<pay:GetTransactionStatusRequest><pay:pspReference>{reference}</pay:pspReference></pay:GetTransactionStatusRequest>"


class SoapTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.sleeps: list[float] = []
        ctx = Context(
            Settings(hang_seconds=30.0, latency_ms=(0, 0)), now=lambda: NOW, sleep=self.sleeps.append
        )
        self.client = TestClient(create_app(ctx))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def call(self, body: str, action: str | None = None, **envelope_args):
        headers = {"Content-Type": "text/xml; charset=utf-8"}
        name = re.search(r"<pay:(\w+)Request", body)
        action = action if action is not None else (name.group(1) if name else None)

        if action:
            headers["SOAPAction"] = f'"{action}"'

        return self.client.post(PATH, content=envelope(body, **envelope_args), headers=headers)

    def parse(self, response) -> ET.Element:
        return ET.fromstring(response.text).find(f"{{{SOAP}}}Body")[0]

    def fields(self, response) -> dict[str, str]:
        return {child.tag.rpartition("}")[2]: (child.text or "") for child in self.parse(response)}

    def fault(self, response) -> tuple[str, str]:
        element = self.parse(response)
        self.assertEqual(element.tag, f"{{{SOAP}}}Fault")
        return element.findtext("faultcode"), element.findtext("faultstring")

    def token(self, number: str = CARDS["success"]) -> str:
        response = self.call(create_token_body(number))
        self.assertEqual(response.status_code, 200)
        return self.fields(response)["cardToken"]


class ProtocolTests(SoapTestCase):
    def test_responses_are_soap_xml(self) -> None:
        response = self.call(create_token_body())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/xml"))
        self.assertEqual(self.parse(response).tag, f"{{{PAY}}}CreateCardTokenResponse")

    def test_authentication_faults(self) -> None:
        for name, args in {
            "no header": {"header": False},
            "wrong password": {"password": "nope"},
            "wrong user": {"user": "someone"},
        }.items():
            with self.subTest(case=name):
                response = self.call(status_body("1"), **args)
                _code, text = self.fault(response)

                self.assertEqual(response.status_code, 500)
                self.assertTrue(text.startswith("[010]"))

    def test_malformed_and_unsafe_xml_is_refused(self) -> None:
        bomb = (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
            f'<soap:Envelope xmlns:soap="{SOAP}"><soap:Body>&b;</soap:Body></soap:Envelope>'
        )
        external = (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
            f'<soap:Envelope xmlns:soap="{SOAP}"><soap:Body>&e;</soap:Body></soap:Envelope>'
        )

        for name, content in {"broken": "<oops", "empty": "", "bomb": bomb, "external entity": external}.items():
            with self.subTest(case=name):
                response = self.client.post(PATH, content=content)

                self.assertEqual(response.status_code, 500)
                self.assertTrue(self.fault(response)[1].startswith("[702]"))
                self.assertNotIn("root:", response.text)

    def test_structural_problems(self) -> None:
        creds = '<soap:Header><pay:Security><pay:Username>AtlasVoyages_TEST</pay:Username><pay:Password>sandbox-secret</pay:Password></pay:Security></soap:Header>'
        bodies = {
            "not an envelope": f'<pay:Other xmlns:pay="{PAY}"/>',
            "empty body": envelope(""),
            "two elements": envelope(status_body("1") + status_body("2")),
            "wrong namespace": envelope('<x:GetTransactionStatusRequest xmlns:x="urn:other"/>'),
            "unknown operation": envelope("<pay:NopeRequest/>"),
            "not a request": envelope("<pay:GetTransactionStatus/>"),
        }
        del creds

        for name, content in bodies.items():
            with self.subTest(case=name):
                response = self.client.post(PATH, content=content)

                self.assertEqual(response.status_code, 500)
                self.assertTrue(self.fault(response)[1].startswith("[702]"))

    def test_soap_action_must_match(self) -> None:
        self.assertEqual(self.call(create_token_body(), action="GetTransactionStatus").status_code, 500)
        self.assertEqual(self.call(create_token_body(), action="CreateCardToken").status_code, 200)

    def test_soap_action_is_optional(self) -> None:
        response = self.client.post(PATH, content=envelope(create_token_body()))

        self.assertEqual(response.status_code, 200)

    def test_xml_in_values_is_escaped(self) -> None:
        response = self.call(status_body("<b>&"))

        self.assertEqual(response.status_code, 500)
        ET.fromstring(response.text)


class TokenTests(SoapTestCase):
    def test_token_shape(self) -> None:
        self.assertRegex(self.token(), r"^ADYC-\d{4}-\d{4}-\d{4}$")

    def test_malformed_cards_give_702_without_the_number(self) -> None:
        for name, body in {
            "letters": create_token_body("4242abcd42424242"),
            "checksum": create_token_body("4242424242424241"),
            "short": create_token_body("4" * 12),
            "month": create_token_body(month="13"),
            "expired": create_token_body(year="2025"),
        }.items():
            with self.subTest(case=name):
                response = self.call(body)

                self.assertEqual(response.status_code, 500)
                self.assertTrue(self.fault(response)[1].startswith("[702]"))
                self.assertNotIn("4242", response.text.replace("4242abcd", "").replace("2424", ""))


class ChargeTests(SoapTestCase):
    def test_authorised(self) -> None:
        response = self.call(charge_body(self.token()))
        fields = self.fields(response)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(fields["resultCode"], "AUTHORISED")
        self.assertRegex(fields["pspReference"], r"^\d{16}$")
        self.assertRegex(fields["processedAt"], r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2} CET$")
        self.assertNotIn("refusalCode", fields)

    def test_sandbox_test_cards(self) -> None:
        for name, number in CARDS.items():
            with self.subTest(card=name):
                response = self.call(charge_body(self.token(number)))

                if name == "success":
                    self.assertEqual((response.status_code, self.fields(response)["resultCode"]), (200, "AUTHORISED"))
                elif name in ("insufficient", "stolen"):
                    fields = self.fields(response)
                    expected = ("51", "Not enough balance") if name == "insufficient" else ("43", "Stolen card")

                    self.assertEqual(response.status_code, 200)  # a refusal is NOT an error
                    self.assertEqual(
                        (fields["resultCode"], fields["refusalCode"], fields["refusalReason"]),
                        ("REFUSED", *expected),
                    )
                else:
                    self.assertEqual(response.status_code, 500)
                    _code, text = self.fault(response)
                    self.assertEqual((_code, text), ("soap:Server", "[905] Internal error \u2014 transaction may not have been processed"))

        self.assertEqual(self.sleeps, [30.0])

    def test_no_idempotency(self) -> None:
        token = self.token()
        first = self.fields(self.call(charge_body(token)))["pspReference"]
        second = self.fields(self.call(charge_body(token)))["pspReference"]

        self.assertNotEqual(first, second)

    def test_validation_faults(self) -> None:
        token = self.token()

        for name, body in {
            "unknown token": charge_body("ADYC-0000-0000-0000"),
            "stripely token": charge_body("tok_st_8Ge2xQb4kR9mVw1c"),
            "gbp": charge_body(token, currency="GBP"),
            "lowercase": charge_body(token, currency="eur"),
            "comma": charge_body(token, value="10,50"),
            "negative": charge_body(token, value="-1.00"),
            "three decimals": charge_body(token, value="1.234"),
        }.items():
            with self.subTest(case=name):
                response = self.call(body)

                self.assertEqual(response.status_code, 500)
                self.assertTrue(self.fault(response)[1].startswith("[702]"))

    def test_usd_is_supported(self) -> None:
        self.assertEqual(self.fields(self.call(charge_body(self.token(), currency="USD")))["resultCode"], "AUTHORISED")


class RefundAndStatusTests(SoapTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reference = self.fields(self.call(charge_body(self.token())))["pspReference"]

    def test_refund_has_a_new_reference(self) -> None:
        fields = self.fields(self.call(refund_body(self.reference)))

        self.assertEqual(fields["resultCode"], "REFUNDED")
        self.assertRegex(fields["pspReference"], r"^\d{16}$")
        self.assertNotEqual(fields["pspReference"], self.reference)

    def test_partial_refunds_and_over_refund(self) -> None:
        self.assertEqual(self.call(refund_body(self.reference, "4.00")).status_code, 200)
        self.assertEqual(self.call(refund_body(self.reference, "6.50")).status_code, 200)

        response = self.call(refund_body(self.reference, "0.01"))

        self.assertEqual(response.status_code, 500)
        self.assertTrue(self.fault(response)[1].startswith("[702]"))

    def test_refund_without_an_amount_is_refused(self) -> None:
        body = (
            "<pay:RefundTransactionRequest><pay:merchantAccount>A</pay:merchantAccount>"
            f"<pay:originalPspReference>{self.reference}</pay:originalPspReference></pay:RefundTransactionRequest>"
        )

        self.assertTrue(self.fault(self.call(body))[1].startswith("[702]"))

    def test_unknown_reference_is_refused(self) -> None:
        for body in (refund_body("0000000000000000"), status_body("0000000000000000")):
            response = self.call(body)

            self.assertEqual(response.status_code, 500)
            self.assertTrue(self.fault(response)[1].startswith("[702]"))

    def test_status(self) -> None:
        self.assertEqual(
            self.fields(self.call(status_body(self.reference))),
            {"pspReference": self.reference, "resultCode": "AUTHORISED"},
        )

        self.call(refund_body(self.reference))

        self.assertEqual(self.fields(self.call(status_body(self.reference)))["resultCode"], "REFUNDED")

    def test_refused_charge_status(self) -> None:
        refused = self.fields(self.call(charge_body(self.token(CARDS["stolen"]))))["pspReference"]

        self.assertEqual(self.fields(self.call(status_body(refused)))["resultCode"], "REFUSED")
