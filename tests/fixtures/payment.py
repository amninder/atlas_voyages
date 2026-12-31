import datetime as dt

import factory

from atlas_voyages.models.enums import AttemptOutcome, Region
from atlas_voyages.models.payment import Payment, PaymentAttempt

from .base import BaseFactory
from .payment_method import PaymentMethodFactory
from .psp import PspFactory


class PaymentFactory(BaseFactory):
    class Meta:
        model = Payment

    idempotency_key = factory.Sequence(lambda n: f"payment-key-{n}")
    merchant_reference = factory.Sequence(lambda n: f"BKG-{n:06d}")
    region = Region.US
    payment_method = factory.SubFactory(PaymentMethodFactory)
    deadline_at = dt.datetime(2026, 8, 10, 12, 5, tzinfo=dt.UTC)
    currency = "USD"
    amount_minor = 1050


class PaymentAttemptFactory(BaseFactory):
    class Meta:
        model = PaymentAttempt

    payment = factory.SubFactory(PaymentFactory)
    psp = factory.SubFactory(PspFactory)
    sequence = factory.Sequence(lambda n: n + 1)
    idempotency_key = factory.Sequence(lambda n: f"fixture-key-{n}")
    currency = "USD"
    amount_minor = 1050
    outcome = AttemptOutcome.SUCCEEDED
    psp_transaction_id = factory.Sequence(lambda n: f"ch_fixture{n:08d}")
