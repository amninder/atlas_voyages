"""Constants for the Adyenta sandbox processor (see ``ADYENTA.md``)."""

ADYENTA_BIND_KEY = "adyenta"
"""Bind key of the database that holds the sandbox's own data."""

SUPPORTED_CURRENCIES = frozenset({"USD", "EUR"})
"""Uppercase ISO 4217 currencies Adyenta accepts."""

TOKEN_PREFIX = "ADYC-"
"""Every Adyenta card token starts with this. Tokens of other providers are refused."""

PSP_REFERENCE_DIGITS = 16
"""Length of a ``pspReference``, which is all digits."""

DEFAULT_USERNAME = "AtlasVoyages_TEST"
"""Sandbox user name from the guide, used when ``ADYENTA_USERNAME`` is not set."""

DEFAULT_PASSWORD = "sandbox-secret"
"""Sandbox password from the guide, used when ``ADYENTA_PASSWORD`` is not set."""

DEFAULT_LATENCY_MS = (300, 800)
"""The sandbox adds a delay in this range to every call."""

PROCESSED_AT_FORMAT = "%d/%m/%Y %H:%M:%S %Z"
"""Format of ``processedAt``: ``DD/MM/YYYY HH:mm:ss z``."""

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
"""SOAP 1.1 envelope namespace."""

PAY_NS = "http://payment.adyenta.com/v12"
"""Namespace of the Adyenta payment service."""

SOAP_PATH = "/soap/Payment/v12"
"""Path of the one SOAP endpoint."""

KIND_AUTHORISATION = "authorisation"
"""Transaction kind of a charge, whether it was authorised or refused."""

KIND_REFUND = "refund"
"""Transaction kind of a refund."""

RESULT_AUTHORISED = "AUTHORISED"
"""``resultCode`` of a successful charge."""

RESULT_REFUSED = "REFUSED"
"""``resultCode`` of a refused charge. It still comes back with HTTP 200."""

RESULT_REFUNDED = "REFUNDED"
"""``resultCode`` of a refund, and of a charge that has been refunded in full."""

REFUSALS = {
    "51": "Not enough balance",
    "43": "Stolen card",
    "05": "Do not honour",
}
"""Refusal code to reason. ``51`` and ``05`` are soft declines, ``43`` is hard."""
