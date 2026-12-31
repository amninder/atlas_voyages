"""Fixtures for :mod:`atlas_voyages.models.ledger`."""

import factory

from atlas_voyages.models.enums import LedgerEntryType
from atlas_voyages.models.ledger import LedgerEntry

from .base import BaseFactory
from .payment import PaymentAttemptFactory


class LedgerEntryFactory(BaseFactory):
    """Builds the ``charge`` entry of a new attempt: +10.50 USD at the attempt's PSP.

    Pass ``entry_type="refund"`` with a negative ``amount_minor`` for money out.
    """

    class Meta:
        """Factory options."""

        model = LedgerEntry

    attempt = factory.SubFactory(PaymentAttemptFactory)
    payment = factory.SelfAttribute("attempt.payment")
    psp = factory.SelfAttribute("attempt.psp")
    psp_code = factory.SelfAttribute("attempt.psp.code")
    entry_type = LedgerEntryType.CHARGE
    amount_minor = 1050
    currency = "USD"
