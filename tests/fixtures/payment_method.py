"""Fixtures for :mod:`atlas_voyages.models.payment_method`."""

import factory

from atlas_voyages.models.payment_method import PaymentMethod, PaymentMethodToken

from .base import BaseFactory
from .customer import CustomerFactory
from .psp import PspFactory


class PaymentMethodFactory(BaseFactory):
    """Builds a Visa :class:`~atlas_voyages.models.payment_method.PaymentMethod`."""

    class Meta:
        """Factory options."""

        model = PaymentMethod

    customer = factory.SubFactory(CustomerFactory)
    brand = "visa"
    last4 = "4242"
    exp_month = 8
    exp_year = 2029


class PaymentMethodTokenFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.payment_method.PaymentMethodToken`."""

    class Meta:
        """Factory options."""

        model = PaymentMethodToken

    payment_method = factory.SubFactory(PaymentMethodFactory)
    psp = factory.SubFactory(PspFactory)
    token = factory.Sequence(lambda n: f"tok_st_fixture{n:08d}")
