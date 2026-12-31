import factory

from atlas_voyages.models.payment_method import PaymentMethod, PaymentMethodToken

from .base import BaseFactory
from .psp import PspFactory


class PaymentMethodFactory(BaseFactory):
    class Meta:
        model = PaymentMethod

    brand = "visa"
    last4 = "4242"
    exp_month = 8
    exp_year = 2029


class PaymentMethodTokenFactory(BaseFactory):
    class Meta:
        model = PaymentMethodToken

    payment_method = factory.SubFactory(PaymentMethodFactory)
    psp = factory.SubFactory(PspFactory)
    token = factory.Sequence(lambda n: f"tok_st_fixture{n:08d}")
