"""Client of the Stripely REST API (see ``Processor_Integrations/stripely.openapi.yaml``)."""

from __future__ import annotations

import collections.abc as cabc
import os

import httpx

from ..errors import ConfigurationError, TransportFailure
from ..http import DEFAULT_TIMEOUT, send
from ..types import CardDetails, ChargeResult, RefundResult, TokenResult
from . import mapping

CODE = "stripely"
DEFAULT_BASE_URL = "http://localhost:4001/v1"
"""Where ``make stripely-mock`` listens."""

IDEMPOTENCY_HEADER = "Idempotency-Key"


class StripelyClient:
    """Talks to Stripely: JSON over HTTPS with a bearer key.

    Stripely supports ``Idempotency-Key`` on charges, so after an ``UNKNOWN`` charge
    the same call can be sent again with the same key. Refunds have no such key, so an
    unknown refund must not be sent again.

    Attributes:
        code: ``"stripely"``.
        idempotent_charges: ``True``.
    """

    code = CODE
    idempotent_charges = True

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        http: httpx.Client | None = None,
        timeout: httpx.Timeout | float = DEFAULT_TIMEOUT,
    ) -> None:
        """Create the client.

        Args:
            base_url (str): The API root, for example ``http://localhost:4001/v1``.
            api_key (str): The secret key, sent as ``Authorization: Bearer <key>``.
            http (httpx.Client | None): An HTTP client to use, for tests. By default a new one is
                made and closed by :meth:`close`.
            timeout (httpx.Timeout | float): Timeouts of the client that is made when ``http`` is
                not given.
        """
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._owns_http = http is None
        self._http = http or httpx.Client(timeout=timeout)

    @classmethod
    def from_env(
        cls, environ: cabc.Mapping[str, str] | None = None, *, http: httpx.Client | None = None
    ) -> StripelyClient:
        """Build a client from ``STRIPELY_BASE_URL`` and ``STRIPELY_API_KEY``.

        Args:
            environ (Mapping[str, str] | None): The variables to read. Defaults to ``os.environ``.
            http (httpx.Client | None): An HTTP client to use, for tests.

        Returns:
            StripelyClient: The client.

        Raises:
            ConfigurationError: ``STRIPELY_API_KEY`` is not set.
        """
        env = os.environ if environ is None else environ
        api_key = env.get("STRIPELY_API_KEY")

        if not api_key:
            raise ConfigurationError("STRIPELY_API_KEY is not set.")

        return cls(env.get("STRIPELY_BASE_URL", DEFAULT_BASE_URL), api_key, http=http)

    def __repr__(self) -> str:
        """Show the address only, never the key."""
        return f"<StripelyClient {self._base_url}>"

    def close(self) -> None:
        """Close the HTTP client if this object made it."""
        if self._owns_http:
            self._http.close()

    def _post(self, path: str, json: dict, headers: dict[str, str] | None = None) -> httpx.Response:
        """POST a JSON body with the bearer key."""
        return send(
            self._http,
            "POST",
            f"{self._base_url}{path}",
            json=json,
            headers={"Authorization": f"Bearer {self._api_key}", **(headers or {})},
        )

    def tokenize(self, card: CardDetails) -> TokenResult:
        """Create a ``tok_st_...`` token from card details.

        Args:
            card (CardDetails): The card.

        Returns:
            TokenResult: The token, or why there is none (for example ``INVALID_REQUEST`` for a card
                that fails the Luhn check).

        Example:
            >>> from atlas_voyages.integrations import CardDetails
            >>> result = clients["stripely"].tokenize(CardDetails("4242424242424242", 8, 2029, "123"))
            >>> result.outcome.value, result.last4
            ('succeeded', '4242')
        """
        body = {
            "card": {
                "number": card.number,
                "exp_month": card.exp_month,
                "exp_year": card.exp_year,
                "cvc": card.cvc,
            }
        }

        try:
            return mapping.token_result(self._post("/tokens", body))
        except TransportFailure as failure:
            return TokenResult(failure.outcome, message=failure.message)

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
            token (str): A Stripely token. Tokens of other vendors are refused.
            amount_minor (int): The amount in minor units, sent as is.
            currency (str): ISO code in any case, sent in lowercase as Stripely wants.
            reference (str): Atlas's reference for the payment.
            idempotency_key (str): Sent as ``Idempotency-Key``. Reusing it returns the original
                answer for 24 hours, so a retry cannot charge twice.

        Returns:
            ChargeResult: The outcome. ``SUCCEEDED`` has the charge id. A decline has its code.

        Example:
            >>> from atlas_voyages.integrations import CardDetails
            >>> token = clients["stripely"].tokenize(CardDetails("4242424242424242", 8, 2029, "123")).token
            >>> result = clients["stripely"].charge(
            ...     token=token, amount_minor=1050, currency="USD", reference="BKG-1", idempotency_key="demo-1"
            ... )
            >>> result.outcome.value, result.succeeded
            ('succeeded', True)
        """
        body = {
            "amount": amount_minor,
            "currency": currency.lower(),
            "source": token,
            "reference": reference,
        }

        try:
            response = self._post("/charges", body, {IDEMPOTENCY_HEADER: idempotency_key})
        except TransportFailure as failure:
            return ChargeResult(failure.outcome, message=failure.message)

        return mapping.charge_result(response)

    def refund(self, *, transaction_id: str, amount_minor: int, currency: str) -> RefundResult:
        """Refund part or all of a charge.

        Args:
            transaction_id (str): The Stripely charge id.
            amount_minor (int): The amount to return, in minor units.
            currency (str): Not used by Stripely, which refunds in the charge's currency.

        Returns:
            RefundResult: The outcome. There is no idempotency key, so an ``UNKNOWN`` refund must
                not be sent again.

        Example:
            >>> from atlas_voyages.integrations import CardDetails
            >>> token = clients["stripely"].tokenize(CardDetails("4242424242424242", 8, 2029, "123")).token
            >>> charge = clients["stripely"].charge(
            ...     token=token, amount_minor=1050, currency="USD", reference="BKG-1", idempotency_key="demo-1"
            ... )
            >>> refund = clients["stripely"].refund(
            ...     transaction_id=charge.transaction_id, amount_minor=400, currency="USD"
            ... )
            >>> refund.outcome.value
            'succeeded'
        """
        del currency

        try:
            response = self._post("/refunds", {"charge": transaction_id, "amount": amount_minor})
        except TransportFailure as failure:
            return RefundResult(failure.outcome, message=failure.message)

        return mapping.refund_result(response)
