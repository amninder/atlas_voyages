"""Fixtures for :mod:`atlas_voyages.models.refund`."""

import factory

from atlas_voyages.models.refund import Refund

from .base import BaseFactory
from .payment import PaymentAttemptFactory


class RefundFactory(BaseFactory):
    """Builds a partial :class:`~atlas_voyages.models.refund.Refund` of a new attempt."""

    class Meta:
        """Factory options."""

        model = Refund

    attempt = factory.SubFactory(PaymentAttemptFactory)
    idempotency_key = factory.Sequence(lambda n: f"refund-key-{n}")
    currency = "USD"
    amount_minor = 500
