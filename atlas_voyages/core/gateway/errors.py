"""Errors of the gateway. Each one knows its HTTP status and its machine-readable code."""

from __future__ import annotations

import typing as t


class GatewayError(Exception):
    """Base of every error the gateway answers with ``{"error": {"code", "message"}}``.

    Attributes:
        status_code: HTTP status of the answer.
        code: Stable machine-readable code that clients can branch on.
        message: Human-readable text. It never contains card data.
    """

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str) -> None:
        """Store the message.

        Args:
            message (str): Human-readable text.
        """
        super().__init__(message)
        self.message = message

    def body(self) -> dict[str, t.Any]:
        """Return the JSON body of the error.

        Returns:
            dict[str, Any]: ``{"error": {"code": ..., "message": ...}}``.

        Example:
            >>> from atlas_voyages.core.gateway.errors import NotFound
            >>> error = NotFound("There is no payment 7.")
            >>> error.status_code, error.body()
            (404, {'error': {'code': 'not_found', 'message': 'There is no payment 7.'}})
        """
        return {"error": {"code": self.code, "message": self.message}}


class AuthenticationRequired(GatewayError):
    """The API key is missing or wrong (401)."""

    status_code = 401
    code = "authentication_required"


class InvalidRequest(GatewayError):
    """The request is well-formed but not acceptable (422)."""

    status_code = 422
    code = "invalid_request"


class NotFound(GatewayError):
    """A resource does not exist (404)."""

    status_code = 404
    code = "not_found"


class Conflict(GatewayError):
    """The request clashes with the current state (409)."""

    status_code = 409
    code = "conflict"


class IdempotencyConflict(Conflict):
    """An idempotency key was reused with different parameters (409)."""

    code = "idempotency_key_reused"


class PspUnavailable(Conflict):
    """The PSP the caller named cannot take this payment, and fallback is off (409)."""

    code = "psp_unavailable"


class NoEligiblePsp(Conflict):
    """No PSP can take this payment: region, currency, token or health rule everyone out (409)."""

    code = "no_eligible_psp"


class NotRefundable(Conflict):
    """The payment is not in a state that can be refunded (409)."""

    code = "payment_not_refundable"


class RefundTooLarge(InvalidRequest):
    """The refund is more than what is left to refund (422)."""

    code = "refund_exceeds_remaining"


class CardRejected(InvalidRequest):
    """Every PSP refused the card details (422)."""

    code = "card_rejected"


class UpstreamUnavailable(GatewayError):
    """No PSP could be reached to do what was asked (502)."""

    status_code = 502
    code = "upstream_unavailable"
