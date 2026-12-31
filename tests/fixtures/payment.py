"""Fixtures for :mod:`atlas_voyages.models.payment`."""

import factory

from atlas_voyages.models.enums import AttemptOutcome
from atlas_voyages.models.payment import Payment, PaymentAttempt

from .base import BaseFactory
from .booking import BookingFactory
from .customer import CustomerFactory
from .psp import PspFactory


class PaymentFactory(BaseFactory):
    """Builds a pending :class:`~atlas_voyages.models.payment.Payment`.

    ``requested_psp`` is left empty, as when the caller did not name a PSP.
    """

    class Meta:
        """Factory options."""

        model = Payment

    booking = factory.SubFactory(BookingFactory)
    customer = factory.SubFactory(CustomerFactory)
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
