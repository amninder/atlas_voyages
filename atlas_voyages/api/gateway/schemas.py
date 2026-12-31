"""Request and response bodies of the gateway API.

Amounts are integers in minor units (1050 is 10.50). Requests refuse unknown fields, so
a misspelled ``amount_minr`` is an error and not a silently missing amount. Card fields
are ``SecretStr``, which never shows its value in a repr or an error.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt

from atlas_voyages.models.enums import Region

MinorUnits = Annotated[StrictInt, Field(ge=1, examples=[1050], description="Integer minor units, above zero.")]


class Request(BaseModel):
    """Base of every request body. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")


class CardIn(Request):
    """Card details. They are sent to the PSPs and never stored.

    Attributes:
        number (SecretStr): Card number. Never stored.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        cvc (SecretStr): Card security code. Never stored.
    """

    number: SecretStr = Field(examples=["4242424242424242"])
    exp_month: StrictInt = Field(ge=1, le=12, examples=[8])
    exp_year: StrictInt = Field(examples=[2029])
    cvc: SecretStr = Field(examples=["123"])


class PaymentMethodIn(Request):
    """Body of ``POST /payment-methods``.

    Attributes:
        card (CardIn): The card details.
    """

    card: CardIn


class PaymentMethodOut(BaseModel):
    """A saved card, with what happened at each PSP.

    Attributes:
        id (int): Primary key.
        brand (str): Card brand, such as ``visa``.
        last4 (str): Last four digits of the card.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        created_at (datetime.datetime): When the row was created.
        psps (dict[str, str]): PSP code to 'succeeded' or why it issued no token. A PSP without a
            token cannot take part in failover.
    """

    id: int
    brand: str
    last4: str
    exp_month: int
    exp_year: int
    created_at: dt.datetime
    psps: dict[str, str] = Field(
        description="PSP code to 'succeeded' or why it issued no token. A PSP without a token cannot take part in failover.",
        examples=[{"stripely": "succeeded", "adyenta": "succeeded"}],
    )


class PaymentIn(Request):
    """Body of ``POST /payments``.

    Attributes:
        payment_method_id (int): Id of the saved card.
        amount_minor (int): Amount in minor units, such as cents.
        currency (str): ISO 4217 currency code.
        region (Region): Where the traffic comes from. Only PSPs serving it are used.
        merchant_reference (str): Atlas's own reference, such as a booking id.
        expires_at (datetime.datetime | None): When the fare expires. Failover stops there. Defaults
            to a few minutes from now.
        psp (str | None): Code of the PSP you want to use.
        allow_fallback (bool): Let other PSPs take over if the named one cannot, or fails.
    """

    payment_method_id: StrictInt
    amount_minor: MinorUnits
    currency: str = Field(pattern=r"^[A-Za-z]{3}$", examples=["USD"])
    region: Region = Field(description="Where the traffic comes from. Only PSPs serving it are used.")
    merchant_reference: str = Field(min_length=1, max_length=128, examples=["BKG-448291"])
    expires_at: dt.datetime | None = Field(
        default=None,
        description="When the fare expires. Failover stops there. Defaults to a few minutes from now.",
    )
    psp: str | None = Field(default=None, description="Code of the PSP you want to use.", examples=["adyenta"])
    allow_fallback: bool = Field(
        default=False,
        description="Let other PSPs take over if the named one cannot, or fails.",
    )


class AttemptOut(BaseModel):
    """One try at one PSP.

    Attributes:
        sequence (int): Position of the attempt, starting at 1.
        psp (str | None): The PSP.
        outcome (str | None): succeeded, soft_decline, hard_decline, invalid_request, auth_error,
            unknown or unavailable. Empty while in flight.
        decline_code (str | None): The vendor's reason for a decline.
        psp_transaction_id (str | None): The vendor's id for the charge.
        error_message (str | None): Free text about what went wrong.
        started_at (datetime.datetime): When the attempt began.
        completed_at (datetime.datetime | None): When the answer came back, or ``None`` while in
            flight.
    """

    sequence: int
    psp: str | None
    outcome: str | None = Field(description="succeeded, soft_decline, hard_decline, invalid_request, auth_error, unknown or unavailable. Empty while in flight.")
    decline_code: str | None
    psp_transaction_id: str | None
    error_message: str | None
    started_at: dt.datetime
    completed_at: dt.datetime | None


class RefundOut(BaseModel):
    """A refund.

    Attributes:
        id (int): Primary key.
        payment_id (int): Id of the payment.
        status (str): pending, succeeded, failed or unknown. Unknown is never retried.
        amount_minor (int): Amount in minor units, such as cents.
        currency (str): ISO 4217 currency code.
        psp_refund_id (str | None): The vendor's id for the refund.
        reason (str | None): Why the refund was made.
        error_message (str | None): Free text about what went wrong.
        created_at (datetime.datetime): When the row was created.
    """

    id: int
    payment_id: int
    status: str = Field(description="pending, succeeded, failed or unknown. Unknown is never retried.")
    amount_minor: int
    currency: str
    psp_refund_id: str | None
    reason: str | None
    error_message: str | None
    created_at: dt.datetime


class PaymentOut(BaseModel):
    """A payment with how it went.

    Attributes:
        id (int): Primary key.
        status (str): pending, succeeded, failed, expired, needs_reconciliation, partially_refunded
            or refunded.
        amount_minor (int): Amount in minor units, such as cents.
        currency (str): ISO 4217 currency code.
        region (str): Traffic region: ``us``, ``eu`` or ``east_asia``.
        merchant_reference (str): Atlas's own reference, such as a booking id.
        payment_method_id (int | None): Id of the saved card.
        requested_psp (str | None): The PSP the caller asked for, if any.
        allow_fallback (bool): Whether other PSPs may take over from the named one.
        deadline_at (datetime.datetime): When failover stops.
        created_at (datetime.datetime): When the row was created.
        attempts (list[AttemptOut]): The tries at PSPs, in order.
        refunds (list[RefundOut]): The refunds.
        refunded_minor (int): What has been refunded, in minor units.
        refundable_minor (int): What can still be refunded, in minor units.
    """

    id: int
    status: str = Field(description="pending, succeeded, failed, expired, needs_reconciliation, partially_refunded or refunded.")
    amount_minor: int
    currency: str
    region: str
    merchant_reference: str
    payment_method_id: int | None
    requested_psp: str | None
    allow_fallback: bool
    deadline_at: dt.datetime
    created_at: dt.datetime
    attempts: list[AttemptOut]
    refunds: list[RefundOut]
    refunded_minor: int
    refundable_minor: int


class RefundIn(Request):
    """Body of ``POST /payments/{id}/refunds``. The amount is always explicit.

    Attributes:
        amount_minor (int): Amount in minor units, such as cents.
        reason (str | None): Why the refund was made.
    """

    amount_minor: MinorUnits
    reason: str | None = Field(default=None, max_length=255)


class HealthOut(BaseModel):
    """The latest health check of a PSP.

    Attributes:
        status (str): Current state.
        checked_at (datetime.datetime): When the check was made.
        latency_ms (int | None): How long the call took, in milliseconds.
    """

    status: str
    checked_at: dt.datetime
    latency_ms: int | None


class PspOut(BaseModel):
    """A PSP and whether it can take payments now.

    Attributes:
        code (str): Short code that does not change.
        name (str): Display name.
        enabled (bool): Whether the PSP is switched on.
        configured (bool): Whether the gateway has a client for it.
        available (bool): Enabled, configured and not recently down.
        priority (int): Order of preference. Lower is tried first.
        currencies (list[str]): ISO currency codes the PSP accepts.
        regions (list[str]): Regions the PSP serves.
        health (HealthOut | None): The latest health check, or ``None`` if there is none.
    """

    code: str
    name: str
    enabled: bool
    configured: bool = Field(description="Whether the gateway has a client for it.")
    available: bool = Field(description="Enabled, configured and not recently down.")
    priority: int
    currencies: list[str]
    regions: list[str]
    health: HealthOut | None


class ErrorBody(BaseModel):
    """The ``error`` object.

    Attributes:
        code (str): Short machine-readable code.
        message (str): Human-readable explanation.
    """

    code: str
    message: str


class ErrorOut(BaseModel):
    """Every error answer has this shape.

    Attributes:
        error (ErrorBody): The error.
    """

    error: ErrorBody


class NetLine(BaseModel):
    """Money for one currency, and one PSP when it is in ``by_psp``.

    Attributes:
        currency (str): ISO 4217 currency code.
        psp (str | None): The PSP.
        charges_minor (int): Money charged, in minor units.
        refunds_minor (int): Refunded, as a positive number.
        net_minor (int): Charges minus refunds. Vendor fees are not subtracted.
        fees_minor (int): Vendor fees, in minor units. Shown but not taken off net.
        charge_count (int): Number of charge entries.
        refund_count (int): Number of refund entries.
    """

    currency: str
    psp: str | None = None
    charges_minor: int
    refunds_minor: int = Field(description="Refunded, as a positive number.")
    net_minor: int = Field(description="Charges minus refunds. Vendor fees are not subtracted.")
    fees_minor: int
    charge_count: int
    refund_count: int


class UnsettledLine(BaseModel):
    """Money whose outcome is not in the ledger.

    Attributes:
        currency (str): ISO 4217 currency code.
        count (int): How many.
        amount_minor (int): Amount in minor units, such as cents.
    """

    currency: str
    count: int
    amount_minor: int


class Unsettled(BaseModel):
    """What finance should chase.

    Attributes:
        payments_needing_reconciliation (list[UnsettledLine]): Payments whose outcome is unknown.
        refunds_unknown (list[UnsettledLine]): Refunds whose outcome is unknown.
    """

    payments_needing_reconciliation: list[UnsettledLine]
    refunds_unknown: list[UnsettledLine]


class NetReportOut(BaseModel):
    """Answer of ``GET /reports/net``.

    Attributes:
        from_ (datetime.date): First day of the report, UTC.
        to (datetime.date): Last day of the report, UTC. Included.
        totals (list[NetLine]): Money per currency.
        by_psp (list[NetLine]): Money per PSP and currency.
        unsettled (Unsettled): Money whose outcome is not in the ledger yet.
    """

    from_: dt.date = Field(alias="from")
    to: dt.date
    totals: list[NetLine]
    by_psp: list[NetLine]
    unsettled: Unsettled

    model_config = ConfigDict(populate_by_name=True)
