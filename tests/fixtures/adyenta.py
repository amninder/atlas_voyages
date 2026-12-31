import factory

from atlas_voyages.constants.adyenta import KIND_AUTHORISATION, RESULT_AUTHORISED
from atlas_voyages.constants.sandbox import CardBehavior
from atlas_voyages.models.adyenta import AdyentaToken, AdyentaTransaction

from .base import BaseFactory

CREATED = 1786372290
"""A fixed Unix time (2026-08-10) for every ``created`` column."""


class AdyentaTokenFactory(BaseFactory):
    class Meta:
        model = AdyentaToken

    id = factory.Sequence(lambda n: f"ADYC-{n // 10**8 % 10**4:04d}-{n // 10**4 % 10**4:04d}-{n % 10**4:04d}")
    brand = "visa"
    last4 = "4242"
    exp_month = 8
    exp_year = 2029
    fingerprint = factory.Sequence(lambda n: f"{n:064x}")
    behavior = CardBehavior.SUCCEED
    pan_ciphertext = b"placeholder-ciphertext"
    pan_nonce = b"placeholder!"
    created = CREATED


class AdyentaTransactionFactory(BaseFactory):
    class Meta:
        model = AdyentaTransaction

    psp_reference = factory.Sequence(lambda n: f"{n + 1:016d}")
    kind = KIND_AUTHORISATION
    result_code = RESULT_AUTHORISED
    merchant_account = "AtlasVoyages"
    merchant_reference = factory.Sequence(lambda n: f"BKG-{n:06d}")
    amount_minor = 1050
    currency = "EUR"
    token = factory.SubFactory(AdyentaTokenFactory)
    card_token = factory.LazyAttribute(lambda txn: txn.token.id if txn.token else None)
    created = CREATED
