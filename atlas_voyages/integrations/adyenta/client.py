"""Client of the Adyenta SOAP service (see ``Processor_Integrations/ADYENTA.md``)."""

from __future__ import annotations

import collections.abc as cabc
import os

import httpx

from atlas_voyages.utils.luhn import detect_brand
from atlas_voyages.utils.pan import normalize_pan

from ..errors import ConfigurationError, TransportFailure
from ..http import DEFAULT_TIMEOUT, send
from ..types import CardDetails, ChargeResult, RefundResult, TokenResult
from . import mapping, soap

CODE = "adyenta"
DEFAULT_URL = "http://localhost:4002/soap/Payment/v12"
"""Where ``make adyenta-mock`` listens."""

DEFAULT_MERCHANT_ACCOUNT = "AtlasVoyages"
_HEADERS = {"Content-Type": "text/xml; charset=utf-8"}
_MINOR_PER_MAJOR = 100


def format_amount(minor: int) -> str:
    """Write minor units as the decimal string Adyenta wants.

    Args:
        minor: The amount in cents, 1 or more.

    Returns:
        For example ``1050`` becomes ``"10.50"``.
    """
    return f"{minor // _MINOR_PER_MAJOR}.{minor % _MINOR_PER_MAJOR:02d}"


class AdyentaClient:
    """Talks to Adyenta: SOAP 1.1 with a ``Security`` header.

    Adyenta has no idempotency, so every accepted charge is a new transaction. After an
    ``UNKNOWN`` charge (fault ``[905]`` or a timeout) there is no reference to look the
    charge up with, so it must never be sent again.

    Attributes:
        code: ``"adyenta"``.
        idempotent_charges: ``False``.
    """

    code = CODE
    idempotent_charges = False

    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        merchant_account: str = DEFAULT_MERCHANT_ACCOUNT,
        *,
        http: httpx.Client | None = None,
        timeout: httpx.Timeout | float = DEFAULT_TIMEOUT,
    ) -> None:
        """Create the client.

        Args:
            url: The SOAP endpoint, for example ``http://localhost:4002/soap/Payment/v12``.
            username: For the ``Security`` header.
            password: For the ``Security`` header.
            merchant_account: The ``merchantAccount`` sent with every request.
            http: An HTTP client to use, for tests. By default a new one is made and
                closed by :meth:`close`.
            timeout: Timeouts of the client that is made when ``http`` is not given.
        """
        self._url = url
        self._username = username
        self._password = password
        self._merchant_account = merchant_account
        self._owns_http = http is None
        self._http = http or httpx.Client(timeout=timeout)

    @classmethod
    def from_env(
        cls, environ: cabc.Mapping[str, str] | None = None, *, http: httpx.Client | None = None
    ) -> AdyentaClient:
        """Build a client from ``ADYENTA_*`` variables.

        Reads ``ADYENTA_URL`` (optional), ``ADYENTA_USERNAME``, ``ADYENTA_PASSWORD`` and
        ``ADYENTA_MERCHANT_ACCOUNT`` (optional).

        Args:
            environ: The variables to read. Defaults to ``os.environ``.
            http: An HTTP client to use, for tests.

        Returns:
            The client.

        Raises:
            ConfigurationError: The user name or the password is not set.
        """
        env = os.environ if environ is None else environ

        for name in ("ADYENTA_USERNAME", "ADYENTA_PASSWORD"):
            if not env.get(name):
                raise ConfigurationError(f"{name} is not set.")

        return cls(
            env.get("ADYENTA_URL", DEFAULT_URL),
            env["ADYENTA_USERNAME"],
            env["ADYENTA_PASSWORD"],
            env.get("ADYENTA_MERCHANT_ACCOUNT", DEFAULT_MERCHANT_ACCOUNT),
            http=http,
        )

    def __repr__(self) -> str:
        """Show the address only, never the credentials."""
        return f"<AdyentaClient {self._url}>"

    def close(self) -> None:
        """Close the HTTP client if this object made it."""
        if self._owns_http:
            self._http.close()

    def _call(self, operation: str, fields: soap.Fields) -> httpx.Response:
        """Send one SOAP operation."""
        body = soap.build_request(operation, self._username, self._password, fields)
        return send(
            self._http,
            "POST",
            self._url,
            content=body.encode(),
            headers={**_HEADERS, "SOAPAction": f'"{operation}"'},
        )

    def tokenize(self, card: CardDetails) -> TokenResult:
        """Create an ``ADYC-...`` token from card details.

        Args:
            card: The card.

        Returns:
            The token, or why there is none. Adyenta does not return brand or last4,
            so they are worked out here from the number.
        """
        fields = {
            "merchantAccount": self._merchant_account,
            "card": {
                "number": card.number,
                "expiryMonth": f"{card.exp_month:02d}",
                "expiryYear": str(card.exp_year),
                "cvc": card.cvc,
            },
        }
        pan = normalize_pan(card.number)
        brand = detect_brand(pan) if pan else None

        try:
            response = self._call("CreateCardToken", fields)
        except TransportFailure as failure:
            return TokenResult(failure.outcome, message=failure.message)

        return mapping.token_result(
            response, brand=brand.value if brand else None, last4=pan[-4:] if pan else None
        )

    def charge(
        self,
        *,
        token: str,
        amount_minor: int,
        currency: str,
        reference: str,
        idempotency_key: str,
    ) -> ChargeResult:
        """Charge a token.

        Args:
            token: An Adyenta token. Tokens of other vendors are refused.
            amount_minor: The amount in minor units, sent as a decimal string.
            currency: ISO code in any case, sent in uppercase as Adyenta wants.
            reference: Sent as ``merchantReference``.
            idempotency_key: Ignored, because Adyenta has no idempotency.

        Returns:
            The outcome. A refusal still has the vendor's ``pspReference``.
        """
        del idempotency_key
        fields = {
            "merchantAccount": self._merchant_account,
            "merchantReference": reference,
            "amount": {"value": format_amount(amount_minor), "currency": currency.upper()},
            "cardToken": token,
        }

        try:
            response = self._call("AuthoriseAndCapture", fields)
        except TransportFailure as failure:
            return ChargeResult(failure.outcome, message=failure.message)

        return mapping.charge_result(response)

    def refund(self, *, transaction_id: str, amount_minor: int, currency: str) -> RefundResult:
        """Refund part or all of a charge.

        Args:
            transaction_id: The ``pspReference`` of the charge.
            amount_minor: The amount to return. Adyenta needs it even for a full refund.
            currency: ISO code in any case. It must match the charge.

        Returns:
            The outcome, with the refund's own new ``pspReference``.
        """
        fields = {
            "merchantAccount": self._merchant_account,
            "originalPspReference": transaction_id,
            "amount": {"value": format_amount(amount_minor), "currency": currency.upper()},
        }

        try:
            response = self._call("RefundTransaction", fields)
        except TransportFailure as failure:
            return RefundResult(failure.outcome, message=failure.message)

        return mapping.refund_result(response)
