"""Fixtures for :mod:`atlas_voyages.models.psp`."""

import factory

from atlas_voyages.models.enums import PspHealthStatus
from atlas_voyages.models.psp import Psp, PspCurrency, PspHealthCheck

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


class PspHealthCheckFactory(BaseFactory):
    """Builds a :class:`~atlas_voyages.models.psp.PspHealthCheck` that says ``up``."""

    class Meta:
        """Factory options."""

        model = PspHealthCheck

    psp = factory.SubFactory(PspFactory)
    status = PspHealthStatus.UP
    latency_ms = 120
