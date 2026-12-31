"""Routes of the gateway API. Each one calls a core service and shapes its answer."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from atlas_voyages.core.payment_methods import service as payment_methods
from atlas_voyages.core.payments import service as payments
from atlas_voyages.core.psp import service as psps
from atlas_voyages.core.refunds import service as refunds
from atlas_voyages.core.reports import service as reports
from atlas_voyages.integrations import CardDetails

from .dependencies import ContextDep, IdempotencyKey
from .schemas import (
    ErrorOut,
    NetReportOut,
    PaymentIn,
    PaymentMethodIn,
    PaymentMethodOut,
    PaymentOut,
    PspOut,
    RefundIn,
    RefundOut,
)

router = APIRouter()

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "Missing or wrong API key."},
    422: {"model": ErrorOut, "description": "Invalid request."},
}
_REPLAY = "201 when the request was carried out, 200 when its Idempotency-Key had been seen and the first answer is returned."


@router.get("/psps", response_model=list[PspOut], responses=_ERRORS, tags=["psps"], summary="List PSPs and their availability")
def list_psps(ctx: ContextDep) -> list[dict[str, Any]]:
    """Show every PSP: what it serves, whether it is enabled and whether it is available now.

    Args:
        ctx (Context): The gateway context.

    Returns:
        list[dict[str, Any]]: One entry per PSP, as in ``PspOut``.
    """
    return psps.list_psps(ctx)


@router.post(
    "/payment-methods",
    status_code=201,
    response_model=PaymentMethodOut,
    responses={**_ERRORS, 502: {"model": ErrorOut, "description": "No PSP could tokenize the card."}},
    tags=["payment methods"],
    summary="Save a card as one token per PSP",
)
def create_payment_method(body: PaymentMethodIn, ctx: ContextDep) -> dict[str, Any]:
    """Tokenize a card at every enabled PSP. The card number and code are not stored.

    Args:
        body (PaymentMethodIn): The card to save.
        ctx (Context): The gateway context.

    Returns:
        dict[str, Any]: The saved card and what each PSP answered, as in ``PaymentMethodOut``.

    Raises:
        CardRejected: Every PSP says the card is invalid.
        UpstreamUnavailable: No PSP could tokenize the card.
    """
    card = body.card
    return payment_methods.create_payment_method(
        ctx,
        CardDetails(
            number=card.number.get_secret_value(),
            exp_month=card.exp_month,
            exp_year=card.exp_year,
            cvc=card.cvc.get_secret_value(),
        ),
    )


@router.post(
    "/payments",
    status_code=201,
    response_model=PaymentOut,
    responses={**_ERRORS, 409: {"model": ErrorOut, "description": "Key reused, or no PSP can take it."}},
    tags=["payments"],
    summary="Charge a saved card",
    description=f"Charges the card, failing over between PSPs until it works or cannot. {_REPLAY} "
    "A declined payment is still a payment: read its `status`.",
)
def create_payment(
    body: PaymentIn, ctx: ContextDep, response: Response, idempotency_key: IdempotencyKey
) -> dict[str, Any]:
    """Create a payment and run it to its end.

    Args:
        body (PaymentIn): What to charge and how.
        ctx (Context): The gateway context.
        response (Response): Used to set the status code: 201 when new, 200 for a repeat.
        idempotency_key (str): The caller's key from the ``Idempotency-Key`` header.

    Returns:
        dict[str, Any]: The payment and its attempts, as in ``PaymentOut``.

    Raises:
        IdempotencyConflict: The key was used for a different request.
        NoEligiblePsp: No PSP can take this payment.
        PspUnavailable: The named PSP is down and fallback is not allowed.
    """
    view, created = payments.create_payment(
        ctx,
        payments.PaymentRequest(
            idempotency_key=idempotency_key,
            payment_method_id=body.payment_method_id,
            amount_minor=body.amount_minor,
            currency=body.currency,
            region=body.region,
            merchant_reference=body.merchant_reference,
            expires_at=body.expires_at,
            psp=body.psp,
            allow_fallback=body.allow_fallback,
        ),
    )
    response.status_code = 201 if created else 200
    return view


@router.get(
    "/payments/{payment_id}",
    response_model=PaymentOut,
    responses={**_ERRORS, 404: {"model": ErrorOut, "description": "No such payment."}},
    tags=["payments"],
    summary="Retrieve a payment",
)
def get_payment(payment_id: int, ctx: ContextDep) -> dict[str, Any]:
    """Return a payment with its attempts and refunds.

    Args:
        payment_id (int): The payment's id.
        ctx (Context): The gateway context.

    Returns:
        dict[str, Any]: The payment with its attempts and refunds.

    Raises:
        NotFound: There is no such payment.
    """
    return payments.get_payment(ctx, payment_id)


@router.post(
    "/payments/{payment_id}/refunds",
    status_code=201,
    response_model=RefundOut,
    responses={
        **_ERRORS,
        404: {"model": ErrorOut, "description": "No such payment."},
        409: {"model": ErrorOut, "description": "Key reused, or the payment cannot be refunded."},
    },
    tags=["refunds"],
    summary="Refund a payment, in part or in full",
    description=f"The amount is always explicit. {_REPLAY}",
)
def create_refund(
    payment_id: int, body: RefundIn, ctx: ContextDep, response: Response, idempotency_key: IdempotencyKey
) -> dict[str, Any]:
    """Refund a payment that succeeded.

    Args:
        payment_id (int): The payment to refund.
        body (RefundIn): The amount and optional reason.
        ctx (Context): The gateway context.
        response (Response): Used to set the status code: 201 when new, 200 for a repeat.
        idempotency_key (str): The caller's key from the ``Idempotency-Key`` header.

    Returns:
        dict[str, Any]: The refund, as in ``RefundOut``.

    Raises:
        NotFound: There is no such payment.
        NotRefundable: The payment has not succeeded or is fully refunded.
        RefundTooLarge: The amount is more than what is left.
        IdempotencyConflict: The key was used for a different refund.
    """
    view, created = refunds.create_refund(
        ctx,
        refunds.RefundRequest(
            payment_id=payment_id,
            idempotency_key=idempotency_key,
            amount_minor=body.amount_minor,
            reason=body.reason,
        ),
    )
    response.status_code = 201 if created else 200
    return view


@router.get(
    "/reports/net",
    response_model=NetReportOut,
    response_model_by_alias=True,
    responses=_ERRORS,
    tags=["reports"],
    summary="Money taken, net of refunds",
    description="Read from the ledger. UTC days, `to` included, default today. Currencies are never added together. "
    "`unsettled` lists payments and refunds whose outcome is unknown and so not in the totals.",
)
def net_report(
    ctx: ContextDep,
    from_: Annotated[dt.date | None, Query(alias="from")] = None,
    to: dt.date | None = None,
) -> dict[str, Any]:
    """Return net money per currency and per PSP.

    Args:
        ctx (Context): The gateway context.
        from_ (datetime.date | None): First day, UTC. Defaults to today.
        to (datetime.date | None): Last day, included. Defaults to ``from``.

    Returns:
        dict[str, Any]: Totals per currency and per PSP, as in ``NetReportOut``.

    Raises:
        InvalidRequest: ``to`` is before ``from`` or the range is over 366 days.
    """
    return reports.net_report(ctx, from_, to)
