import factory

from atlas_voyages.models.enums import LedgerEntryType
from atlas_voyages.models.ledger import LedgerEntry

from .base import BaseFactory
from .payment import PaymentAttemptFactory


class LedgerEntryFactory(BaseFactory):
    class Meta:
        model = LedgerEntry

    attempt = factory.SubFactory(PaymentAttemptFactory)
    payment = factory.SelfAttribute("attempt.payment")
    psp = factory.SelfAttribute("attempt.psp")
    psp_code = factory.SelfAttribute("attempt.psp.code")
    entry_type = LedgerEntryType.CHARGE
    amount_minor = 1050
    currency = "USD"
