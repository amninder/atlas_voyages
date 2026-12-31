"""Fixtures for :mod:`atlas_voyages.models.customer`."""

import factory

from atlas_voyages.models.customer import Customer

from .base import BaseFactory


class CustomerFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.customer.Customer` with a unique e-mail."""

    class Meta:
        """Factory options."""

        model = Customer

    email = factory.Sequence(lambda n: f"customer{n}@example.com")
    full_name = factory.Sequence(lambda n: f"Test Customer {n}")
