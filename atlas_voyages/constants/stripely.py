"""Constants for the Stripely sandbox processor (see ``stripely.openapi.yaml``)."""

from .sandbox import DEFAULT_BEHAVIOR, DEFAULT_HANG_SECONDS, TEST_CARDS, CardBehavior

__all__ = [
    "API_KEY_PREFIX",
    "CHARGE_PREFIX",
    "DEFAULT_BEHAVIOR",
    "DEFAULT_HANG_SECONDS",
    "IDEMPOTENCY_TTL_SECONDS",
    "ID_RANDOM_LENGTH",
    "REFUND_PREFIX",
    "STATUS_SUCCEEDED",
    "STRIPELY_BIND_KEY",
    "SUPPORTED_CURRENCIES",
    "TEST_CARDS",
    "TOKEN_PREFIX",
    "CardBehavior",
]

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

STATUS_SUCCEEDED = "succeeded"
"""Status of a successful charge or refund."""
