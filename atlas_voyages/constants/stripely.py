"""Constants for the Stripely sandbox processor (see ``stripely.openapi.yaml``)."""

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

SUPPORTED_CURRENCIES = frozenset({"usd", "gbp"})
"""Lowercase ISO 4217 currencies Stripely accepts."""

STRIPELY_BIND_KEY = "stripely"
"""Bind key of the database that holds the sandbox's own data."""

TOKEN_PREFIX = "tok_st_"
"""Every Stripely card token starts with this. Tokens of other providers are refused."""

CHARGE_PREFIX = "ch_"
"""Prefix of charge ids."""

REFUND_PREFIX = "re_"
"""Prefix of refund ids."""

ID_RANDOM_LENGTH = 16
"""Random characters after the prefix of a token, charge or refund id."""

API_KEY_PREFIX = "sk_test_atlas_"
"""Prefix of an accepted sandbox API key when no exact key is configured."""

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60
"""How long a replayed ``Idempotency-Key`` returns the original response."""

DEFAULT_HANG_SECONDS = 30.0
"""How long the ``4000 0000 0000 5900`` card stays silent before it fails."""

STATUS_SUCCEEDED = "succeeded"
"""Status of a successful charge or refund."""
