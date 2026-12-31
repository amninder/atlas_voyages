"""Fixtures for :mod:`atlas_voyages.models.supplier`."""

import factory

from atlas_voyages.models.enums import ProductType
from atlas_voyages.models.supplier import Supplier

from .base import BaseFactory


class SupplierFactory(BaseFactory):
    """Builds a flight :class:`~atlas_voyages.models.supplier.Supplier`."""

    class Meta:
        """Factory options."""

        model = Supplier

    code = factory.Sequence(lambda n: f"supplier{n}")
    name = factory.Sequence(lambda n: f"Test Supplier {n}")
    product_type = ProductType.FLIGHT
