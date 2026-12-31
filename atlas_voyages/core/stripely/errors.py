"""Errors of the Stripely API, shaped like its ``ErrorResponse`` schema."""

from __future__ import annotations

import dataclasses
import typing as t

from atlas_voyages.constants.stripely import CardBehavior

DECLINE_MESSAGES = {
    CardBehavior.INSUFFICIENT_FUNDS: "Your card has insufficient funds.",
    CardBehavior.STOLEN_CARD: "Your card was declined.",
}
"""Message of each decline behaviour."""

DECLINE_BEHAVIORS = frozenset(DECLINE_MESSAGES)
"""Card behaviours that answer with a 402 decline."""


class StripelyError(Exception):
    """Base of every error the sandbox answers with an ``{"error": {...}}`` body.

    Attributes:
        status_code: HTTP status of the answer.
        error_type: ``error.type`` in the body.
        message: ``error.message`` in the body. It never contains card data.
    """

    status_code = 500
    error_type = "api_error"

    def __init__(self, message: str) -> None:
        """Store the message.

        Args:
            message (str): Human-readable text for ``error.message``.
        """
        super().__init__(message)
        self.message = message

    def body(self) -> dict[str, t.Any]:
        """Return the JSON body of the error.

        Returns:
            dict[str, Any]: ``{"error": {"type": ..., "message": ...}}``.

        Example:
            >>> from atlas_voyages.core.stripely.errors import NotFoundError
            >>> NotFoundError("No such charge.").body()
            {'error': {'type': 'invalid_request_error', 'message': 'No such charge.'}}
        """
        return {"error": {"type": self.error_type, "message": self.message}}


class InvalidRequestError(StripelyError):
    """The request is malformed or refers to something that does not exist (400)."""

    status_code = 400
    error_type = "invalid_request_error"


class NotFoundError(InvalidRequestError):
    """A retrieved object does not exist (404)."""

    status_code = 404


class AuthenticationError(StripelyError):
    """The API key is missing or wrong (401)."""

    status_code = 401
    error_type = "authentication_error"


class ApiError(StripelyError):
    """The processor failed. Whether a charge was created is unknown (500)."""

    def __init__(self, message: str = "Something went wrong on Stripely's end.") -> None:
        """Use the standard Stripely message by default.

        Args:
            message (str): Text for ``error.message``.
        """
        super().__init__(message)


class CardDeclinedError(StripelyError):
    """A card decline (402). The service turns it into a ``Reply`` so it can be replayed."""

    status_code = 402
    error_type = "card_error"

    def __init__(self, behavior: CardBehavior) -> None:
        """Build the decline for a card behaviour.

        Args:
            behavior (CardBehavior): ``INSUFFICIENT_FUNDS`` (soft) or ``STOLEN_CARD`` (hard).
        """
        super().__init__(DECLINE_MESSAGES[behavior])
        self.decline_code = behavior.value

    def body(self) -> dict[str, t.Any]:
        """Return the ``card_declined`` body with its ``decline_code``.

        Returns:
            dict[str, Any]: ``{"error": {"type": "card_error", "code": "card_declined", ...}}``.
        """
        return {
            "error": {
                "type": self.error_type,
                "code": "card_declined",
                "decline_code": self.decline_code,
                "message": self.message,
            }
        }


@dataclasses.dataclass(frozen=True)
class Reply:
    """A finished answer: an HTTP status and a JSON body.

    Attributes:
        status_code (int): HTTP status.
        body (dict[str, Any]): JSON-serialisable body.
    """

    status_code: int
    body: dict[str, t.Any]
