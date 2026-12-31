import factory

from atlas_voyages.models.enums import PspHealthStatus, Region
from atlas_voyages.models.psp import Psp, PspCurrency, PspHealthCheck, PspRegion

from .base import BaseFactory


class PspFactory(BaseFactory):
    class Meta:
        model = Psp

    code = factory.Sequence(lambda n: f"psp{n}")
    name = factory.Sequence(lambda n: f"Test PSP {n}")


class PspCurrencyFactory(BaseFactory):
    class Meta:
        model = PspCurrency

    psp = factory.SubFactory(PspFactory)
    currency = "USD"


class PspRegionFactory(BaseFactory):
    class Meta:
        model = PspRegion

    psp = factory.SubFactory(PspFactory)
    region = Region.US


class PspHealthCheckFactory(BaseFactory):
    class Meta:
        model = PspHealthCheck

    psp = factory.SubFactory(PspFactory)
    status = PspHealthStatus.UP
    latency_ms = 120
