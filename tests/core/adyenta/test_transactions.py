import datetime as dt

import sqlalchemy as sa

from atlas_voyages.core.adyenta.auth import Credentials
from atlas_voyages.core.adyenta.errors import (
    AuthenticationFault,
    InternalFault,
    ValidationFault,
)
from atlas_voyages.core.adyenta.service import handle
from atlas_voyages.core.adyenta.settings import Context, Settings
from atlas_voyages.models.adyenta import AdyentaTransaction
from atlas_voyages.models.core import db_session

from .support import CREDENTIALS, NOW, AdyentaTestCase, amount

INSUFFICIENT = "4000000000009995"
STOLEN = "4000000000009979"
SYSTEM_ERROR = "4000000000000119"
HANG = "4000000000005900"
REFERENCE = r"^\d{16}$"


class TransactionTestCase(AdyentaTestCase):
    def count(self) -> int:
        try:
            return db_session.scalar(sa.select(sa.func.count()).select_from(AdyentaTransaction))
        finally:
            db_session.remove()


class AuthoriseAndCaptureTests(TransactionTestCase):
    def test_authorised(self) -> None:
        result = self.charge(self.token())

        self.assertEqual(list(result), ["pspReference", "resultCode", "processedAt"])
        self.assertRegex(result["pspReference"], REFERENCE)
        self.assertEqual(result["resultCode"], "AUTHORISED")
        self.assertEqual(
            result["processedAt"],
            dt.datetime.fromtimestamp(NOW, dt.timezone(dt.timedelta(hours=1), "CET")).strftime("%d/%m/%Y %H:%M:%S CET"),
        )
        self.assertRegex(result["processedAt"], r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2} CET$")

    def test_refusals_are_normal_answers_with_their_own_reference(self) -> None:
        for number, code, reason in [(INSUFFICIENT, "51", "Not enough balance"), (STOLEN, "43", "Stolen card")]:
            with self.subTest(code=code):
                result = self.charge(self.token(number))

                self.assertEqual(list(result), ["pspReference", "resultCode", "refusalCode", "refusalReason"])
                self.assertEqual(
                    (result["resultCode"], result["refusalCode"], result["refusalReason"]),
                    ("REFUSED", code, reason),
                )
                self.assertRegex(result["pspReference"], REFERENCE)

        self.assertEqual(self.count(), 2)

    def test_system_errors_store_nothing(self) -> None:
        with self.assertRaises(InternalFault) as caught:
            self.charge(self.token(SYSTEM_ERROR))

        self.assertEqual(caught.exception.faultstring, "[905] Internal error \u2014 transaction may not have been processed")
        self.assertEqual(caught.exception.faultcode, "soap:Server")
        self.assertEqual((self.sleeps, self.count()), ([], 0))

    def test_hang_card_waits_then_fails(self) -> None:
        with self.assertRaises(InternalFault):
            self.charge(self.token(HANG))

        self.assertEqual((self.sleeps, self.count()), ([30.0], 0))

    def test_there_is_no_idempotency(self) -> None:
        token = self.token()
        first, second = self.charge(token), self.charge(token)

        self.assertNotEqual(first["pspReference"], second["pspReference"])
        self.assertEqual(self.count(), 2)

    def test_validation(self) -> None:
        token = self.token()
        cases = {
            "unknown token": {"cardToken": "ADYC-0000-0000-0000"},
            "stripely token": {"cardToken": "tok_st_8Ge2xQb4kR9mVw1c"},
            "no token": {"cardToken": ""},
            "currency GBP": {"amount": amount(currency="GBP")},
            "lowercase currency": {"amount": amount(currency="eur")},
            "malformed amount": {"amount": amount("10,50")},
            "zero amount": {"amount": amount("0.00")},
            "no amount": {"amount": ""},
            "no reference": {"merchantReference": ""},
            "no account": {"merchantAccount": ""},
        }

        for name, overrides in cases.items():
            with self.subTest(case=name), self.assertRaises(ValidationFault) as caught:
                self.charge(token, **overrides)

            self.assertEqual(caught.exception.code, "702")

        self.assertEqual(self.count(), 0)

    def test_usd_and_eur_both_work(self) -> None:
        token = self.token()

        for currency in ("USD", "EUR"):
            with self.subTest(currency=currency):
                self.assertEqual(self.charge(token, amount=amount(currency=currency))["resultCode"], "AUTHORISED")


class RefundTests(TransactionTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reference = self.charge(self.token())["pspReference"]

    def test_full_refund_has_a_new_reference(self) -> None:
        result = self.refund(self.reference)

        self.assertEqual(list(result), ["pspReference", "resultCode"])
        self.assertEqual(result["resultCode"], "REFUNDED")
        self.assertRegex(result["pspReference"], REFERENCE)
        self.assertNotEqual(result["pspReference"], self.reference)

    def test_partial_refunds_add_up(self) -> None:
        self.refund(self.reference, "3.00")
        self.refund(self.reference, "7.50")

        with self.assertRaises(ValidationFault) as caught:
            self.refund(self.reference, "0.01")

        self.assertIn("remaining", caught.exception.message)

    def test_over_refund_in_one_go(self) -> None:
        with self.assertRaises(ValidationFault):
            self.refund(self.reference, "10.51")

        self.assertEqual(self.count(), 1)

    def test_unknown_refused_and_refund_references_are_refused(self) -> None:
        refused = self.charge(self.token(INSUFFICIENT))["pspReference"]
        refund_ref = self.refund(self.reference, "1.00")["pspReference"]

        for name, reference in {"unknown": "0000000000000000", "refused": refused, "a refund": refund_ref, "empty": ""}.items():
            with self.subTest(case=name), self.assertRaises(ValidationFault):
                self.refund(reference)

    def test_currency_must_match_and_amount_is_required(self) -> None:
        with self.assertRaises(ValidationFault):
            self.refund(self.reference, "1.00", "USD")

        with self.assertRaises(ValidationFault):
            self.run_op("RefundTransaction", {"merchantAccount": "A", "originalPspReference": self.reference})


class StatusTests(TransactionTestCase):
    def status(self, reference: str) -> dict[str, str]:
        return self.run_op("GetTransactionStatus", {"pspReference": reference})

    def test_statuses(self) -> None:
        charge = self.charge(self.token())["pspReference"]
        refused = self.charge(self.token(STOLEN))["pspReference"]

        self.assertEqual(self.status(charge), {"pspReference": charge, "resultCode": "AUTHORISED"})
        self.assertEqual(self.status(refused)["resultCode"], "REFUSED")

        partial = self.refund(charge, "4.00")["pspReference"]
        self.assertEqual(self.status(charge)["resultCode"], "AUTHORISED")
        self.assertEqual(self.status(partial)["resultCode"], "REFUNDED")

        self.refund(charge, "6.50")
        self.assertEqual(self.status(charge)["resultCode"], "REFUNDED")

    def test_unknown_reference(self) -> None:
        for reference in ("0000000000000000", ""):
            with self.subTest(reference=reference), self.assertRaises(ValidationFault):
                self.status(reference)

    def test_a_charge_that_never_returned_cannot_be_looked_up(self) -> None:
        with self.assertRaises(InternalFault):
            self.charge(self.token(SYSTEM_ERROR))

        with self.assertRaises(ValidationFault):
            self.status("8816281234567890")


class ServiceTests(AdyentaTestCase):
    def test_credentials(self) -> None:
        for name, credentials in {
            "missing": None,
            "wrong password": Credentials("AtlasVoyages_TEST", "nope"),
            "wrong user": Credentials("someone", "sandbox-secret"),
        }.items():
            with self.subTest(case=name), self.assertRaises(AuthenticationFault) as caught:
                handle(self.ctx, "GetTransactionStatus", credentials, {"pspReference": "1"})

            self.assertEqual(caught.exception.code, "010")

    def test_auth_is_checked_before_the_request(self) -> None:
        with self.assertRaises(AuthenticationFault):
            handle(self.ctx, "AuthoriseAndCapture", None, {})

    def test_unknown_operation(self) -> None:
        with self.assertRaises(ValidationFault):
            handle(self.ctx, "Nope", CREDENTIALS, {})

    def test_password_is_not_in_repr(self) -> None:
        self.assertNotIn("sandbox-secret", repr(CREDENTIALS))
        self.assertNotIn("sandbox-secret", repr(Settings()))


class LatencyTests(AdyentaTestCase):
    latency_ms = (300, 800)

    def test_every_call_sleeps_in_the_range(self) -> None:
        self.token()
        self.assertEqual(self.sleeps, [0.55])

        with self.assertRaises(AuthenticationFault):
            handle(self.ctx, "GetTransactionStatus", None, {})

        self.assertEqual(self.sleeps, [0.55, 0.55])

    def test_default_settings_use_the_documented_range(self) -> None:
        self.assertEqual(Settings().latency_ms, (300, 800))
        low, high = Settings().latency_ms
        self.assertTrue(all(low <= Context(Settings()).uniform(low, high) <= high for _ in range(50)))

    def test_settings_from_env(self) -> None:
        settings = Settings.from_env({"ADYENTA_USERNAME": "u", "ADYENTA_PASSWORD": "p", "ADYENTA_LATENCY_MS": "10-20"})

        self.assertEqual((settings.username, settings.password, settings.latency_ms), ("u", "p", (10, 20)))
        self.assertEqual(Settings.from_env({"ADYENTA_LATENCY_MS": "0"}).latency_ms, (0, 0))
