from unittest import mock

import sqlalchemy as sa

from atlas_voyages.constants.stripely import IDEMPOTENCY_TTL_SECONDS
from atlas_voyages.core.stripely import charges
from atlas_voyages.core.stripely.errors import (
    ApiError,
    InvalidRequestError,
    NotFoundError,
)
from atlas_voyages.models.core import db_session
from atlas_voyages.models.stripely import StripelyCharge, StripelyIdempotencyKey

from .support import NOW, StripelyTestCase

INSUFFICIENT_FUNDS = "4000000000009995"
STOLEN = "4000000000009979"
API_ERROR = "4000000000000119"
HANG = "4000000000005900"


class ChargeTestCase(StripelyTestCase):
    def charge_count(self) -> int:
        try:
            return db_session.scalar(sa.select(sa.func.count()).select_from(StripelyCharge))
        finally:
            db_session.remove()


class CreateChargeTests(ChargeTestCase):
    def test_success(self) -> None:
        source = self.token()
        reply = self.charge(source)

        self.assertEqual(reply.status_code, 201)
        self.assertEqual(
            {k: v for k, v in reply.body.items() if k != "id"},
            {
                "object": "charge",
                "status": "succeeded",
                "amount": 1050,
                "currency": "usd",
                "source": source,
                "reference": "BKG-448291",
                "created": NOW,
            },
        )
        self.assertTrue(reply.body["id"].startswith("ch_"))
        self.assertEqual(self.charge_count(), 1)

    def test_declines(self) -> None:
        for number, code in [(INSUFFICIENT_FUNDS, "insufficient_funds"), (STOLEN, "stolen_card")]:
            with self.subTest(code=code):
                reply = self.charge(self.token(number))
                error = reply.body["error"]

                self.assertEqual(reply.status_code, 402)
                self.assertEqual(
                    (error["type"], error["code"], error["decline_code"]),
                    ("card_error", "card_declined", code),
                )

        self.assertEqual(self.charge_count(), 0)

    def test_processor_failure(self) -> None:
        with self.assertRaises(ApiError):
            self.charge(self.token(API_ERROR))

        self.assertEqual(self.sleeps, [])
        self.assertEqual(self.charge_count(), 0)

    def test_hanging_card_waits_then_fails(self) -> None:
        with self.assertRaises(ApiError):
            self.charge(self.token(HANG))

        self.assertEqual(self.sleeps, [30.0])
        self.assertEqual(self.charge_count(), 0)

    def test_validation(self) -> None:
        source = self.token()
        cases = {
            "unknown token": {"source": "tok_st_doesnotexist"},
            "foreign token": {"source": "ADYC-8841-2296-0034"},
            "unsupported currency": {"currency": "eur"},
            "uppercase currency": {"currency": "USD"},
            "zero amount": {"amount": 0},
            "bool amount": {"amount": True},
        }

        for name, overrides in cases.items():
            with self.subTest(case=name), self.assertRaises(InvalidRequestError):
                self.charge(**{"source": source, **overrides})

        self.assertEqual(self.charge_count(), 0)

    def test_tokens_are_reusable(self) -> None:
        source = self.token()

        self.assertNotEqual(self.charge(source).body["id"], self.charge(source).body["id"])
        self.assertEqual(self.charge_count(), 2)


class IdempotencyTests(ChargeTestCase):
    def test_replay_returns_the_original_and_charges_once(self) -> None:
        source = self.token()
        first = self.charge(source, idempotency_key="key-1")
        second = self.charge(source, idempotency_key="key-1")

        self.assertEqual(first, second)
        self.assertEqual(self.charge_count(), 1)

    def test_replay_ignores_changed_parameters(self) -> None:
        source = self.token()
        first = self.charge(source, idempotency_key="key-1")
        second = self.charge(source, idempotency_key="key-1", amount=9999)

        self.assertEqual(second.body["amount"], 1050)
        self.assertEqual(first, second)

    def test_declines_are_replayed(self) -> None:
        source = self.token(INSUFFICIENT_FUNDS)

        self.assertEqual(
            self.charge(source, idempotency_key="key-1"),
            self.charge(source, idempotency_key="key-1"),
        )

    def test_processor_failures_are_not_remembered(self) -> None:
        with self.assertRaises(ApiError):
            self.charge(self.token(API_ERROR), idempotency_key="key-1")

        self.assertIsNone(db_session.get(StripelyIdempotencyKey, "key-1"))
        db_session.remove()

    def test_different_keys_make_different_charges(self) -> None:
        source = self.token()

        self.assertNotEqual(
            self.charge(source, idempotency_key="a").body["id"],
            self.charge(source, idempotency_key="b").body["id"],
        )

    def test_key_expires_after_24_hours(self) -> None:
        source = self.token()
        first = self.charge(source, idempotency_key="key-1")
        self.now[0] += IDEMPOTENCY_TTL_SECONDS - 1
        self.assertEqual(self.charge(source, idempotency_key="key-1"), first)

        self.now[0] += 1
        second = self.charge(source, idempotency_key="key-1")

        self.assertNotEqual(second.body["id"], first.body["id"])
        self.assertEqual(self.charge_count(), 2)

    def test_concurrent_duplicate_loses_cleanly(self) -> None:
        source = self.token()
        winner = self.charge(source, idempotency_key="key-1")
        real = charges._stored_reply
        calls = []

        def miss_once(*args, **kwargs):
            calls.append(1)
            return None if len(calls) == 1 else real(*args, **kwargs)

        with mock.patch.object(charges, "_stored_reply", side_effect=miss_once):
            loser = self.charge(source, idempotency_key="key-1")

        self.assertEqual(loser, winner)
        self.assertEqual(self.charge_count(), 1)


class GetChargeTests(ChargeTestCase):
    def test_found_and_not_found(self) -> None:
        created = self.charge(self.token()).body

        self.assertEqual(charges.get_charge(self.ctx, created["id"]), created)

        with self.assertRaises(NotFoundError):
            charges.get_charge(self.ctx, "ch_missing")
