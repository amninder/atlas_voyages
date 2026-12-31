import factory

from atlas_voyages.constants.stripely import CardBehavior
from atlas_voyages.models.stripely import (
    StripelyCharge,
    StripelyIdempotencyKey,
    StripelyRefund,
    StripelyToken,
)

from .base import BaseFactory

CREATED = 1786372290
"""A fixed Unix time (2026-08-10) for every ``created`` column."""


class StripelyTokenFactory(BaseFactory):
    class Meta:
        model = StripelyToken

    id = factory.Sequence(lambda n: f"tok_st_{n:016d}")
    brand = "visa"
    last4 = "4242"
    exp_month = 8
    exp_year = 2029
    fingerprint = factory.Sequence(lambda n: f"{n:064x}")
    behavior = CardBehavior.SUCCEED
    pan_ciphertext = b"placeholder-ciphertext"
    pan_nonce = b"placeholder!"
    created = CREATED


class StripelyChargeFactory(BaseFactory):
    class Meta:
        model = StripelyCharge

    id = factory.Sequence(lambda n: f"ch_{n:016d}")
    token = factory.SubFactory(StripelyTokenFactory)
    source = factory.LazyAttribute(lambda charge: charge.token.id)
    amount = 1050
    currency = "usd"
    reference = factory.Sequence(lambda n: f"BKG-{n:06d}")
    status = "succeeded"
    created = CREATED


class StripelyRefundFactory(BaseFactory):
    class Meta:
        model = StripelyRefund

    id = factory.Sequence(lambda n: f"re_{n:016d}")
    charge = factory.SubFactory(StripelyChargeFactory)
    charge_id = factory.LazyAttribute(lambda refund: refund.charge.id)
    amount = 500
    status = "succeeded"
    created = CREATED


class StripelyIdempotencyKeyFactory(BaseFactory):
    class Meta:
        model = StripelyIdempotencyKey

    key = factory.Sequence(lambda n: f"fixture-idem-{n}")
    status_code = 201
    response = factory.LazyFunction(dict)
    created = CREATED
