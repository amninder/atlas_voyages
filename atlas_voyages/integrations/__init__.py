"""Clients of the payment vendors (PSPs). No database access.

Each client turns our common calls (tokenize, charge, refund) into the vendor's own
protocol and turns the vendor's answer into the common vocabulary of
:class:`~atlas_voyages.models.enums.AttemptOutcome`. Clients never raise for
anything the vendor or the network does: every outcome is a result. The gateway core
decides what to do with it and what to save.
"""

from .errors import ConfigurationError
from .registry import build_clients
from .types import CardDetails, ChargeResult, PspClient, RefundResult, TokenResult

__all__ = [
    "CardDetails",
    "ChargeResult",
    "ConfigurationError",
    "PspClient",
    "RefundResult",
    "TokenResult",
    "build_clients",
]
