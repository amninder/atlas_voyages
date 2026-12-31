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
    """Card details. They are sent to the PSPs and never stored."""

    number: SecretStr = Field(examples=["4242424242424242"])
    exp_month: StrictInt = Field(ge=1, le=12, examples=[8])
    exp_year: StrictInt = Field(examples=[2029])
    cvc: SecretStr = Field(examples=["123"])


class PaymentMethodIn(Request):
    """Body of ``POST /payment-methods``."""

    card: CardIn


class PaymentMethodOut(BaseModel):
    """A saved card, with what happened at each PSP."""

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
    """Body of ``POST /payments``."""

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
    """One try at one PSP."""

    sequence: int
    psp: str | None
    outcome: str | None = Field(description="succeeded, soft_decline, hard_decline, invalid_request, auth_error, unknown or unavailable. Empty while in flight.")
    decline_code: str | None
    psp_transaction_id: str | None
    error_message: str | None
    started_at: dt.datetime
    completed_at: dt.datetime | None


class RefundOut(BaseModel):
    """A refund."""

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
    """A payment with how it went."""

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
    """Body of ``POST /payments/{id}/refunds``. The amount is always explicit."""

    amount_minor: MinorUnits
    reason: str | None = Field(default=None, max_length=255)


class HealthOut(BaseModel):
    """The latest health check of a PSP."""

    status: str
    checked_at: dt.datetime
    latency_ms: int | None


class PspOut(BaseModel):
    """A PSP and whether it can take payments now."""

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
    """The ``error`` object."""

    code: str
    message: str


class ErrorOut(BaseModel):
    """Every error answer has this shape."""

    error: ErrorBody


class NetLine(BaseModel):
    """Money for one currency, and one PSP when it is in ``by_psp``."""

    currency: str
    psp: str | None = None
    charges_minor: int
    refunds_minor: int = Field(description="Refunded, as a positive number.")
    net_minor: int = Field(description="Charges minus refunds. Vendor fees are not subtracted.")
    fees_minor: int
    charge_count: int
    refund_count: int


class UnsettledLine(BaseModel):
    """Money whose outcome is not in the ledger."""

    currency: str
    count: int
    amount_minor: int


class Unsettled(BaseModel):
    """What finance should chase."""

    payments_needing_reconciliation: list[UnsettledLine]
    refunds_unknown: list[UnsettledLine]


class NetReportOut(BaseModel):
    """Answer of ``GET /reports/net``."""

    from_: dt.date = Field(alias="from")
    to: dt.date
    totals: list[NetLine]
    by_psp: list[NetLine]
    unsettled: Unsettled

    model_config = ConfigDict(populate_by_name=True)
