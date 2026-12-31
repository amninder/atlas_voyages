"""factory_boy fixtures, one module per ``atlas_voyages.models`` module.

Import them from here: ``from tests.fixtures import BookingFactory``. They save through
``db_session``, so set up a database first (see ``tests/models/support.py``).
"""

from .adyenta import AdyentaTokenFactory, AdyentaTransactionFactory
from .booking import BookingFactory, BookingItemFactory
from .customer import CustomerFactory
from .payment import PaymentAttemptFactory, PaymentFactory
from .payment_method import PaymentMethodFactory, PaymentMethodTokenFactory
from .psp import PspCurrencyFactory, PspFactory, PspHealthCheckFactory
from .refund import RefundFactory
from .stripely import (
    StripelyChargeFactory,
    StripelyIdempotencyKeyFactory,
    StripelyRefundFactory,
    StripelyTokenFactory,
)
from .supplier import SupplierFactory

__all__ = [
    "AdyentaTokenFactory",
    "AdyentaTransactionFactory",
    "BookingFactory",
    "BookingItemFactory",
    "CustomerFactory",
    "PaymentAttemptFactory",
    "PaymentFactory",
    "PaymentMethodFactory",
    "PaymentMethodTokenFactory",
    "PspCurrencyFactory",
    "PspFactory",
    "PspHealthCheckFactory",
    "RefundFactory",
    "StripelyChargeFactory",
    "StripelyIdempotencyKeyFactory",
    "StripelyRefundFactory",
    "StripelyTokenFactory",
    "SupplierFactory",
]
