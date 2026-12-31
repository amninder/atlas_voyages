"""Fixtures for :mod:`atlas_voyages.models.payment`."""

import datetime as dt

import factory

from atlas_voyages.models.enums import AttemptOutcome, Region
from atlas_voyages.models.payment import Payment, PaymentAttempt

from .base import BaseFactory
from .payment_method import PaymentMethodFactory
from .psp import PspFactory


class PaymentFactory(BaseFactory):
    """Builds a pending :class:`~atlas_voyages.models.payment.Payment`.

    ``requested_psp`` is left empty, as when the caller did not name a PSP. The
    deadline is fixed (2026-08-10 12:05 UTC) so tests do not depend on the clock.
    """

    class Meta:
        """Factory options."""

        model = Payment

    idempotency_key = factory.Sequence(lambda n: f"payment-key-{n}")
    merchant_reference = factory.Sequence(lambda n: f"BKG-{n:06d}")
    region = Region.US
    payment_method = factory.SubFactory(PaymentMethodFactory)
    deadline_at = dt.datetime(2026, 8, 10, 12, 5, tzinfo=dt.UTC)
    currency = "USD"
    amount_minor = 1050


class PaymentAttemptFactory(BaseFactory):
    """Builds a successful :class:`~atlas_voyages.models.payment.PaymentAttempt`.

    ``sequence`` and ``idempotency_key`` are unique, so several attempts can share a
    payment. No token is attached.
    """

    class Meta:
        """Factory options."""

        model = PaymentAttempt

    payment = factory.SubFactory(PaymentFactory)
    psp = factory.SubFactory(PspFactory)
    sequence = factory.Sequence(lambda n: n + 1)
    idempotency_key = factory.Sequence(lambda n: f"fixture-key-{n}")
    currency = "USD"
    amount_minor = 1050
    outcome = AttemptOutcome.SUCCEEDED
    psp_transaction_id = factory.Sequence(lambda n: f"ch_fixture{n:08d}")
