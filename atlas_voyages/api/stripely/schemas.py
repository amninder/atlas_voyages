"""Request and response bodies of the Stripely API (see ``stripely.openapi.yaml``)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt


class Card(BaseModel):
    """Card details to tokenize."""

    number: str = Field(examples=["4242424242424242"])
    exp_month: StrictInt = Field(ge=1, le=12, examples=[8])
    exp_year: StrictInt = Field(examples=[2029])
    cvc: str = Field(examples=["123"])


class TokenRequest(BaseModel):
    """Body of ``POST /tokens``."""

    card: Card


class Token(BaseModel):
    """A card token. Only these are accepted as a charge source."""

    id: str = Field(examples=["tok_st_8Ge2xQb4kR9mVw1c"])
    object: Literal["token"]
    brand: str = Field(examples=["visa"])
    last4: str = Field(examples=["4242"])
    created: int = Field(description="Unix epoch seconds.")


class ChargeRequest(BaseModel):
    """Body of ``POST /charges``. The amount is an integer in minor units."""

    amount: Annotated[StrictInt, Field(ge=1, examples=[1050])]
    currency: str = Field(description="Lowercase ISO 4217: usd or gbp.", examples=["usd"])
    source: str = Field(examples=["tok_st_8Ge2xQb4kR9mVw1c"])
    reference: str = Field(examples=["BKG-448291"])


class Charge(BaseModel):
    """A successful charge."""

    id: str = Field(examples=["ch_3PxK2mQ8rT1vY7aB"])
    object: Literal["charge"]
    status: Literal["succeeded"]
    amount: int
    currency: Literal["usd", "gbp"]
    source: str
    reference: str
    created: int = Field(description="Unix epoch seconds.")


class RefundRequest(BaseModel):
    """Body of ``POST /refunds``. An omitted amount refunds what is left."""

    charge: str = Field(examples=["ch_3PxK2mQ8rT1vY7aB"])
    amount: Annotated[StrictInt, Field(ge=1)] | None = None


class Refund(BaseModel):
    """A refund of a charge."""

    id: str = Field(examples=["re_1QaB3cD4eF5gH6iJ"])
    object: Literal["refund"]
    charge: str
    status: Literal["succeeded"]
    amount: int
    created: int = Field(description="Unix epoch seconds.")


class ErrorBody(BaseModel):
    """The ``error`` object."""

    type: Literal["card_error", "invalid_request_error", "api_error", "authentication_error"]
    code: Literal["card_declined"] | None = None
    decline_code: Literal["insufficient_funds", "stolen_card"] | None = None
    message: str


class ErrorResponse(BaseModel):
    """Every error answer has this shape."""

    error: ErrorBody
