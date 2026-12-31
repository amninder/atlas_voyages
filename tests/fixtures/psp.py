"""Fixtures for :mod:`atlas_voyages.models.psp`."""

import factory

from atlas_voyages.models.enums import PspHealthStatus, Region
from atlas_voyages.models.psp import Psp, PspCurrency, PspHealthCheck, PspRegion

from .base import BaseFactory


class PspFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.psp.Psp` with a unique code."""

    class Meta:
        """Factory options."""

        model = Psp

    code = factory.Sequence(lambda n: f"psp{n}")
    name = factory.Sequence(lambda n: f"Test PSP {n}")


class PspCurrencyFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.psp.PspCurrency` for a new PSP."""

    class Meta:
        """Factory options."""

        model = PspCurrency

    psp = factory.SubFactory(PspFactory)
    currency = "USD"


class PspRegionFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.psp.PspRegion` for a new PSP, in the US."""

    class Meta:
        """Factory options."""

        model = PspRegion

    psp = factory.SubFactory(PspFactory)
    region = Region.US


class PspHealthCheckFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.psp.PspHealthCheck` that says ``up``."""

    class Meta:
        """Factory options."""

        model = PspHealthCheck

    psp = factory.SubFactory(PspFactory)
    status = PspHealthStatus.UP
    latency_ms = 120
