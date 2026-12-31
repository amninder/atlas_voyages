"""Routes of the Stripely API. Each one calls a core service and returns its answer."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from atlas_voyages.core.stripely import charges, refunds, tokens

from .dependencies import ContextDep
from .schemas import (
    Charge,
    ChargeRequest,
    ErrorResponse,
    Refund,
    RefundRequest,
    Token,
    TokenRequest,
)

router = APIRouter()

_AUTH = {401: {"model": ErrorResponse, "description": "Missing or invalid API key."}}
_INVALID = {400: {"model": ErrorResponse, "description": "Invalid request."}}


@router.post(
    "/tokens",
    status_code=201,
    response_model=Token,
    responses={**_INVALID, **_AUTH},
    tags=["tokens"],
    summary="Create a card token",
)
def create_token(body: TokenRequest, ctx: ContextDep) -> dict[str, Any]:
    """Tokenize a card. Succeeds even for test cards that decline when charged."""
    card = body.card
    return tokens.create_token(
        ctx, number=card.number, exp_month=card.exp_month, exp_year=card.exp_year, cvc=card.cvc
    )


@router.post(
    "/charges",
    status_code=201,
    response_model=Charge,
    responses={
        **_INVALID,
        **_AUTH,
        402: {"model": ErrorResponse, "description": "Card declined."},
        500: {"model": ErrorResponse, "description": "Processor failure."},
    },
    tags=["charges"],
    summary="Create a charge",
)
def create_charge(
    body: ChargeRequest,
    ctx: ContextDep,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    """Charge a token. Replaying an ``Idempotency-Key`` returns the original answer."""
    reply = charges.create_charge(
        ctx,
        amount=body.amount,
        currency=body.currency,
        source=body.source,
        reference=body.reference,
        idempotency_key=idempotency_key,
    )
    return JSONResponse(reply.body, status_code=reply.status_code)


@router.get(
    "/charges/{charge_id}",
    response_model=Charge,
    responses={404: {"model": ErrorResponse, "description": "No such charge."}},
    tags=["charges"],
    summary="Retrieve a charge",
)
def get_charge(charge_id: str, ctx: ContextDep) -> dict[str, Any]:
    """Return a charge by id."""
    return charges.get_charge(ctx, charge_id)


@router.post(
    "/refunds",
    status_code=201,
    response_model=Refund,
    responses={**_INVALID, **_AUTH},
    tags=["refunds"],
    summary="Create a refund",
)
def create_refund(body: RefundRequest, ctx: ContextDep) -> dict[str, Any]:
    """Refund a charge. An omitted ``amount`` refunds what has not been refunded yet."""
    return refunds.create_refund(ctx, charge_id=body.charge, amount=body.amount)
