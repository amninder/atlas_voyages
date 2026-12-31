from __future__ import annotations

import collections.abc as cabc
import typing as t

import httpx
from fastapi.testclient import TestClient

from atlas_voyages.api.adyenta.app import create_app as create_adyenta_app
from atlas_voyages.api.stripely.app import create_app as create_stripely_app
from atlas_voyages.core.adyenta.settings import Context as AdyentaContext
from atlas_voyages.core.adyenta.settings import Settings as AdyentaSettings
from atlas_voyages.core.stripely.settings import Context as StripelyContext
from atlas_voyages.core.stripely.settings import Settings as StripelySettings
from atlas_voyages.integrations import CardDetails

NOW = 1786372290
"""A fixed clock: 2026-08-10."""

STRIPELY_URL = "http://testserver/v1"
ADYENTA_URL = "http://testserver/soap/Payment/v12"
STRIPELY_KEY = "sk_test_atlas_51xK"
ADYENTA_USER = "AtlasVoyages_TEST"
ADYENTA_PASSWORD = "sandbox-secret"

GOOD = "4242424242424242"
INSUFFICIENT = "4000000000009995"
STOLEN = "4000000000009979"
SYSTEM_ERROR = "4000000000000119"
HANG = "4000000000005900"


def card(number: str = GOOD, **overrides: t.Any) -> CardDetails:
    return CardDetails(**{"number": number, "exp_month": 8, "exp_year": 2029, "cvc": "123", **overrides})


def start_stripely() -> TestClient:
    ctx = StripelyContext(StripelySettings(hang_seconds=30.0), now=lambda: NOW, sleep=lambda _: None)
    client = TestClient(create_stripely_app(ctx))
    client.__enter__()
    return client


def start_adyenta() -> TestClient:
    ctx = AdyentaContext(
        AdyentaSettings(hang_seconds=30.0, latency_ms=(0, 0)), now=lambda: NOW, sleep=lambda _: None
    )
    client = TestClient(create_adyenta_app(ctx))
    client.__enter__()
    return client


def stop(client: TestClient) -> None:
    client.__exit__(None, None, None)


class Recorder:
    def __init__(self, answer: cabc.Callable[[httpx.Request], httpx.Response] | Exception) -> None:
        self.requests: list[httpx.Request] = []
        self._answer = answer

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)

        if isinstance(self._answer, Exception):
            raise self._answer

        return self._answer(request)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]


def json_answer(status: int, body: t.Any) -> Recorder:
    return Recorder(lambda _: httpx.Response(status, json=body))


def text_answer(status: int, text: str) -> Recorder:
    return Recorder(lambda _: httpx.Response(status, text=text))


def soap_answer(status: int, body: str) -> Recorder:
    soap = (
        '<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:pay="http://payment.adyenta.com/v12"><soap:Body>' + body + "</soap:Body></soap:Envelope>"
    )
    return text_answer(status, soap)


def fault(text: str) -> str:
    return f"<soap:Fault><faultcode>soap:Server</faultcode><faultstring>{text}</faultstring></soap:Fault>"
