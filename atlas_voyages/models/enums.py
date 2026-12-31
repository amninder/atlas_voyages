"""String enums shared by the models. Values are stored as plain strings."""

import enum


class Region(enum.StrEnum):
    """Where a payment comes from. It decides which PSPs may serve it."""

    US = "us"
    EU = "eu"
    EAST_ASIA = "east_asia"


class PaymentStatus(enum.StrEnum):
    """Lifecycle of a payment.

    ``NEEDS_RECONCILIATION`` means a PSP outcome is unknown and cannot be looked up, so
    the payment is never retried on its own. ``EXPIRED`` means the deadline passed
    before any PSP accepted the charge.
    """

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"
    NEEDS_RECONCILIATION = "needs_reconciliation"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class AttemptOutcome(enum.StrEnum):
    """Our own vocabulary for what a PSP answered, the same for every PSP.

    ``UNKNOWN`` means the request may have reached the PSP and may have been processed
    (a 500, a timeout after sending). ``UNAVAILABLE`` means it certainly did not
    (connection refused, rate limited), so trying another PSP is always safe.
    """

    SUCCEEDED = "succeeded"
    SOFT_DECLINE = "soft_decline"
    HARD_DECLINE = "hard_decline"
    INVALID_REQUEST = "invalid_request"
    AUTH_ERROR = "auth_error"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"


class RefundStatus(enum.StrEnum):
    """Lifecycle of a refund.

    ``PENDING`` is a refund that is being sent. ``UNKNOWN`` is one whose outcome is not
    known (a timeout, a 500): it is never sent again, and it still counts against the
    refundable amount until someone reconciles it. ``FAILED`` released its amount.
    """

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


class PspHealthStatus(enum.StrEnum):
    """Result of one availability check of a PSP."""

    UP = "up"
    DEGRADED = "degraded"
    DOWN = "down"


class LedgerEntryType(enum.StrEnum):
    """What kind of money movement a ledger entry records."""

    CHARGE = "charge"
    REFUND = "refund"
    FEE = "fee"
