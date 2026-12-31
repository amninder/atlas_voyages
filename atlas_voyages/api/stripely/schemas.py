"""Request and response bodies of the Stripely API (see ``stripely.openapi.yaml``)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt


class Card(BaseModel):
    """Card details to tokenize.

    Attributes:
        number (str): Card number.
        exp_month (int): Card expiry month, 1 to 12.
        exp_year (int): Card expiry year, four digits.
        cvc (str): Card security code. Never stored.
    """

    number: str = Field(examples=["4242424242424242"])
    exp_month: StrictInt = Field(ge=1, le=12, examples=[8])
    exp_year: StrictInt = Field(examples=[2029])
    cvc: str = Field(examples=["123"])


class TokenRequest(BaseModel):
    """Body of ``POST /tokens``.

    Attributes:
        card (Card): The card details.
    """

    card: Card


class Token(BaseModel):
    """A card token. Only these are accepted as a charge source.

    Attributes:
        id (str): The token id, starting with ``tok_``.
        object (Literal['token']): Always ``token``.
        brand (str): Card brand, such as ``visa``.
        last4 (str): Last four digits of the card.
        created (int): Unix epoch seconds.
    """

    id: str = Field(examples=["tok_st_8Ge2xQb4kR9mVw1c"])
    object: Literal["token"]
    brand: str = Field(examples=["visa"])
    last4: str = Field(examples=["4242"])
    created: int = Field(description="Unix epoch seconds.")


class ChargeRequest(BaseModel):
    """Body of ``POST /charges``. The amount is an integer in minor units.

    Attributes:
        amount (int): Amount in minor units.
        currency (str): Lowercase ISO 4217: usd or gbp.
        source (str): The card the charge was made with.
        reference (str): A reference.
    """

    amount: Annotated[StrictInt, Field(ge=1, examples=[1050])]
    currency: str = Field(description="Lowercase ISO 4217: usd or gbp.", examples=["usd"])
    source: str = Field(examples=["tok_st_8Ge2xQb4kR9mVw1c"])
    reference: str = Field(examples=["BKG-448291"])


class Charge(BaseModel):
    """A successful charge.

    Attributes:
        id (str): The charge id, starting with ``ch_``.
        object (Literal['charge']): Always ``charge``.
        status (Literal['succeeded']): Always ``succeeded``. A decline is an error, not a charge.
        amount (int): Amount in minor units.
        currency (Literal['usd', 'gbp']): ISO 4217 currency code.
        source (str): The card the charge was made with.
        reference (str): A reference.
        created (int): Unix epoch seconds.
    """

    id: str = Field(examples=["ch_3PxK2mQ8rT1vY7aB"])
    object: Literal["charge"]
    status: Literal["succeeded"]
    amount: int
    currency: Literal["usd", "gbp"]
    source: str
    reference: str
    created: int = Field(description="Unix epoch seconds.")


class RefundRequest(BaseModel):
    """Body of ``POST /refunds``. An omitted amount refunds what is left.

    Attributes:
        charge (str): The charge the refund belongs to.
        amount (int | None): Amount in minor units. Defaults to the whole charge.
    """

    charge: str = Field(examples=["ch_3PxK2mQ8rT1vY7aB"])
    amount: Annotated[StrictInt, Field(ge=1)] | None = None


class Refund(BaseModel):
    """A refund of a charge.

    Attributes:
        id (str): The refund id, starting with ``re_``.
        object (Literal['refund']): Always ``refund``.
        charge (str): The charge the refund belongs to.
        status (Literal['succeeded']): Always ``succeeded``.
        amount (int): Amount in minor units.
        created (int): Unix epoch seconds.
    """

    id: str = Field(examples=["re_1QaB3cD4eF5gH6iJ"])
    object: Literal["refund"]
    charge: str
    status: Literal["succeeded"]
    amount: int
    created: int = Field(description="Unix epoch seconds.")


class ErrorBody(BaseModel):
    """The ``error`` object.

    Attributes:
        type (Literal['card_error', 'invalid_request_error', 'api_error', 'authentication_error']):
            Error type.
        code (Literal['card_declined'] | None): Short machine-readable code.
        decline_code (Literal['insufficient_funds', 'stolen_card'] | None): The decline code, if the
            error is a decline.
        message (str): Human-readable explanation.
    """

    type: Literal["card_error", "invalid_request_error", "api_error", "authentication_error"]
    code: Literal["card_declined"] | None = None
    decline_code: Literal["insufficient_funds", "stolen_card"] | None = None
    message: str


class ErrorResponse(BaseModel):
    """Every error answer has this shape.

    Attributes:
        error (ErrorBody): The error.
    """

    error: ErrorBody
