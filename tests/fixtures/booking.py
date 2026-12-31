"""Fixtures for :mod:`atlas_voyages.models.booking`."""

import factory

from atlas_voyages.models.booking import Booking, BookingItem
from atlas_voyages.models.enums import ProductType

from .base import BaseFactory
from .customer import CustomerFactory
from .supplier import SupplierFactory


class BookingFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.booking.Booking` with a unique reference."""

    class Meta:
        """Factory options."""

        model = Booking

    reference = factory.Sequence(lambda n: f"BKG-{n:06d}")
    customer = factory.SubFactory(CustomerFactory)
    currency = "USD"
    total_amount_minor = 1050


class BookingItemFactory(BaseFactory):
    """Builds a flight :class:`~atlas_voyages.models.booking.BookingItem`."""

    class Meta:
        """Factory options."""

        model = BookingItem

    booking = factory.SubFactory(BookingFactory)
    supplier = factory.SubFactory(SupplierFactory)
    product_type = ProductType.FLIGHT
    description = "JFK-LHR"
    currency = "USD"
    amount_minor = 1050
