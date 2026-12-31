"""Helpers for the integration tests: real mock vendors in memory, and fake transports."""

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
    """Return card details for a sandbox card."""
    return CardDetails(**{"number": number, "exp_month": 8, "exp_year": 2029, "cvc": "123", **overrides})


def start_stripely() -> TestClient:
    """Start the Stripely mock in memory, with a fixed clock and no real sleeping."""
    ctx = StripelyContext(StripelySettings(hang_seconds=30.0), now=lambda: NOW, sleep=lambda _: None)
    client = TestClient(create_stripely_app(ctx))
    client.__enter__()
    return client


def start_adyenta() -> TestClient:
    """Start the Adyenta mock in memory, with a fixed clock, no latency and no real sleeping."""
    ctx = AdyentaContext(
        AdyentaSettings(hang_seconds=30.0, latency_ms=(0, 0)), now=lambda: NOW, sleep=lambda _: None
    )
    client = TestClient(create_adyenta_app(ctx))
    client.__enter__()
    return client


def stop(client: TestClient) -> None:
    """Stop a mock started with ``start_*``."""
    client.__exit__(None, None, None)


class Recorder:
    """An HTTP transport that records requests and answers from a function.

    Attributes:
        requests: Every request received, in order.
    """

    def __init__(self, answer: cabc.Callable[[httpx.Request], httpx.Response] | Exception) -> None:
        """Create the recorder.

        Args:
            answer: A function that makes the response, or an exception to raise.
        """
        self.requests: list[httpx.Request] = []
        self._answer = answer

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Record the request and answer it."""
        self.requests.append(request)

        if isinstance(self._answer, Exception):
            raise self._answer

        return self._answer(request)

    def client(self) -> httpx.Client:
        """Return an HTTP client that sends everything to this recorder."""
        return httpx.Client(transport=httpx.MockTransport(self))

    @property
    def last(self) -> httpx.Request:
        """Return the latest request."""
        return self.requests[-1]


def json_answer(status: int, body: t.Any) -> Recorder:
    """Return a recorder that always answers with a JSON body."""
    return Recorder(lambda _: httpx.Response(status, json=body))


def text_answer(status: int, text: str) -> Recorder:
    """Return a recorder that always answers with a text body."""
    return Recorder(lambda _: httpx.Response(status, text=text))


def soap_answer(status: int, body: str) -> Recorder:
    """Return a recorder that answers with a SOAP envelope around ``body``."""
    soap = (
        '<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:pay="http://payment.adyenta.com/v12"><soap:Body>' + body + "</soap:Body></soap:Envelope>"
    )
    return text_answer(status, soap)


def fault(text: str) -> str:
    """Return the body of a SOAP fault with the given ``faultstring``."""
    return f"<soap:Fault><faultcode>soap:Server</faultcode><faultstring>{text}</faultstring></soap:Fault>"
