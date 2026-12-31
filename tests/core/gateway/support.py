from __future__ import annotations

import datetime as dt
import typing as t
import unittest

import sqlalchemy as sa

from atlas_voyages.core.gateway.database import dispose_database, init_database
from atlas_voyages.core.gateway.settings import Context, Settings
from atlas_voyages.core.payment_methods.service import create_payment_method
from atlas_voyages.core.payments.service import PaymentRequest, create_payment
from atlas_voyages.core.psp.seed import seed_psps
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import (
    CardDetails,
    ChargeResult,
    RefundResult,
    TokenResult,
)
from atlas_voyages.models import (
    LedgerEntry,
    Payment,
    PaymentAttempt,
    PspHealthCheck,
    Refund,
)
from atlas_voyages.models.enums import AttemptOutcome as O
from atlas_voyages.models.enums import Region

START = dt.datetime(2026, 8, 10, 12, 0, tzinfo=dt.UTC)
CARD = CardDetails("4242424242424242", 8, 2029, "987")


def ok(reference: str = "ch_1") -> ChargeResult:
    return ChargeResult(O.SUCCEEDED, transaction_id=reference)


def soft() -> ChargeResult:
    return ChargeResult(O.SOFT_DECLINE, decline_code="insufficient_funds", message="no funds")


def hard() -> ChargeResult:
    return ChargeResult(O.HARD_DECLINE, decline_code="stolen_card", message="stolen")


def out(outcome: O) -> ChargeResult:
    return ChargeResult(outcome, message=outcome.value)


class FakeClient:
    def __init__(self, code: str, *, idempotent: bool, script: t.Iterable[t.Any] = ()) -> None:
        self.code = code
        self.idempotent_charges = idempotent
        self.script = list(script)
        self.refund_script: list[RefundResult] = []
        self.token_outcome = O.SUCCEEDED
        self.charges: list[dict[str, t.Any]] = []
        self.refunds: list[dict[str, t.Any]] = []
        self.on_charge: t.Callable[[dict[str, t.Any]], None] | None = None
        self._tokens = 0

    def tokenize(self, card: CardDetails) -> TokenResult:
        self._tokens += 1

        if self.token_outcome is not O.SUCCEEDED:
            return TokenResult(self.token_outcome, message=f"{self.code} says {self.token_outcome.value}")

        return TokenResult(O.SUCCEEDED, token=f"tok-{self.code}-{self._tokens}", brand="visa", last4=card.number[-4:])

    def charge(self, **kwargs: t.Any) -> ChargeResult:
        self.charges.append(kwargs)

        if self.on_charge:
            self.on_charge(kwargs)

        if not self.script:
            raise AssertionError(f"{self.code} was called more often than the test expected")

        answer = self.script.pop(0)

        if isinstance(answer, Exception):
            raise answer

        return answer

    def refund(self, **kwargs: t.Any) -> RefundResult:
        self.refunds.append(kwargs)

        if not self.refund_script:
            raise AssertionError(f"{self.code} refund was called more often than the test expected")

        answer = self.refund_script.pop(0)

        if isinstance(answer, Exception):
            raise answer

        return answer

    def close(self) -> None:
        pass


class GatewayTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = [START]
        self.stripely = FakeClient("stripely", idempotent=True)
        self.adyenta = FakeClient("adyenta", idempotent=False)
        self.ctx = Context(
            Settings(api_key="test-key"),
            {"stripely": self.stripely, "adyenta": self.adyenta},
            now=lambda: self.clock[0],
        )
        init_database(self.ctx.settings)
        self.addCleanup(dispose_database)

        with unit_of_work() as session:
            seed_psps(session)

        self.method_id = create_payment_method(self.ctx, CARD)["id"]
        self.counter = 0

    def advance(self, seconds: float) -> None:
        self.clock[0] += dt.timedelta(seconds=seconds)

    def request(self, **overrides: t.Any) -> PaymentRequest:
        self.counter += 1
        args = {
            "idempotency_key": f"pay-{self.counter}", "payment_method_id": self.method_id,
            "amount_minor": 1050, "currency": "USD", "region": Region.US, "merchant_reference": "BKG-1",
        }  # fmt: skip
        return PaymentRequest(**{**args, **overrides})

    def pay(self, script_stripely: t.Iterable[t.Any] = (), script_adyenta: t.Iterable[t.Any] = (), **overrides: t.Any):
        self.stripely.script.extend(script_stripely)
        self.adyenta.script.extend(script_adyenta)
        return create_payment(self.ctx, self.request(**overrides))

    def query(self, statement: t.Any) -> list[t.Any]:
        with unit_of_work() as session:
            return [row for row in session.execute(statement.execution_options(include_deleted=True)).all()]

    def count(self, model: type) -> int:
        return self.query(sa.select(sa.func.count()).select_from(model))[0][0]

    def ledger(self) -> list[tuple[str, int, str, str]]:
        rows = self.query(
            sa.select(LedgerEntry.entry_type, LedgerEntry.amount_minor, LedgerEntry.currency, LedgerEntry.psp_code).order_by(LedgerEntry.id)
        )
        return [(r[0].value, r[1], r[2], r[3]) for r in rows]


__all__ = ["CARD", "START", "FakeClient", "GatewayTestCase", "Payment", "PaymentAttempt", "PspHealthCheck", "Refund", "hard", "ok", "out", "soft"]
