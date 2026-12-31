"""String enums shared by the models. Values are stored as plain strings."""

import enum


class ProductType(enum.StrEnum):
    """What a supplier sells."""

    FLIGHT = "flight"
    HOTEL = "hotel"
    EXPERIENCE = "experience"


class BookingStatus(enum.StrEnum):
    """Lifecycle of a booking or of one item in it."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class PaymentStatus(enum.StrEnum):
    """Lifecycle of a payment. ``UNKNOWN`` means a PSP outcome is unresolved."""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class AttemptOutcome(enum.StrEnum):
    """Our own vocabulary for what a PSP answered, the same for every PSP."""

    SUCCEEDED = "succeeded"
    SOFT_DECLINE = "soft_decline"
    HARD_DECLINE = "hard_decline"
    INVALID_REQUEST = "invalid_request"
    AUTH_ERROR = "auth_error"
    UNKNOWN = "unknown"


class RefundStatus(enum.StrEnum):
    """Lifecycle of a refund."""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class PspHealthStatus(enum.StrEnum):
    """Result of one availability check of a PSP."""

    UP = "up"
    DEGRADED = "degraded"
    DOWN = "down"
