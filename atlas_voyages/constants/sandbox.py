"""Constants shared by the sandbox processors (Stripely and Adyenta)."""

from enum import StrEnum


class CardBehavior(StrEnum):
    """What a charge does, decided from the card number when the token is created."""

    SUCCEED = "succeed"
    INSUFFICIENT_FUNDS = "insufficient_funds"
    STOLEN_CARD = "stolen_card"
    API_ERROR = "api_error"
    HANG = "hang"


TEST_CARDS: dict[str, CardBehavior] = {
    "4242424242424242": CardBehavior.SUCCEED,
    "4000000000009995": CardBehavior.INSUFFICIENT_FUNDS,
    "4000000000009979": CardBehavior.STOLEN_CARD,
    "4000000000000119": CardBehavior.API_ERROR,
    "4000000000005900": CardBehavior.HANG,
}
"""Sandbox test cards. Any other well-formed card number behaves like the first one."""

DEFAULT_BEHAVIOR = CardBehavior.SUCCEED
"""Behaviour of a well-formed card number that is not a listed test card."""

DEFAULT_HANG_SECONDS = 30.0
"""How long the ``4000 0000 0000 5900`` card stays silent before it fails."""
