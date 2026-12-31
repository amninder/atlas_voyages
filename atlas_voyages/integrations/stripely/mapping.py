"""Turn Stripely HTTP answers into common results. Pure functions, no I/O."""

from __future__ import annotations

import typing as t

import httpx

from atlas_voyages.models.enums import AttemptOutcome

from ..http import clip
from ..types import ChargeResult, RefundResult, TokenResult

SOFT_DECLINE_CODES = frozenset({"insufficient_funds"})
"""Decline codes that another vendor might still accept.

Any decline code not listed here is treated as a hard decline, because retrying a
card the issuer may have flagged is worse than giving up too early.
"""

CREATED = 201
CARD_DECLINED = 402
UNAUTHORIZED = 401
FORBIDDEN = 403
RATE_LIMITED = 429
SERVER_ERROR = 500


def _json(response: httpx.Response) -> dict[str, t.Any]:
    """Return the JSON object of a response, or ``{}`` if it has none."""
    try:
        body = response.json()
    except ValueError:
        return {}

    return body if isinstance(body, dict) else {}


def _error(response: httpx.Response) -> dict[str, t.Any]:
    """Return the ``error`` object of an answer, or ``{}``."""
    error = _json(response).get("error")
    return error if isinstance(error, dict) else {}


def failure_outcome(status: int) -> AttemptOutcome:
    """Map the status of a failed call to an outcome.

    Args:
        status (int): The HTTP status.

    Returns:
        AttemptOutcome: ``AUTH_ERROR`` for 401 and 403, ``UNAVAILABLE`` for 429 (the vendor did not
            process it), ``INVALID_REQUEST`` for other 4xx, and ``UNKNOWN`` for 5xx and for anything
            unexpected, since work may have started.
    """
    if status in (UNAUTHORIZED, FORBIDDEN):
        return AttemptOutcome.AUTH_ERROR

    if status == RATE_LIMITED:
        return AttemptOutcome.UNAVAILABLE

    if 400 <= status < SERVER_ERROR:
        return AttemptOutcome.INVALID_REQUEST

    return AttemptOutcome.UNKNOWN


def token_result(response: httpx.Response) -> TokenResult:
    """Map the answer of ``POST /tokens``.

    Args:
        response (httpx.Response): The HTTP answer.

    Returns:
        TokenResult: The outcome, token and card details.
    """
    body = _json(response)

    if response.status_code == CREATED:
        if isinstance(body.get("id"), str) and body["id"]:
            return TokenResult(
                AttemptOutcome.SUCCEEDED,
                token=body["id"],
                brand=clip(body.get("brand")),
                last4=clip(body.get("last4")),
            )

        return TokenResult(AttemptOutcome.UNKNOWN, message="malformed success answer")

    return TokenResult(
        failure_outcome(response.status_code), message=clip(_error(response).get("message"))
    )


def charge_result(response: httpx.Response) -> ChargeResult:
    """Map the answer of ``POST /charges``.

    A 201 is a success. A 402 is a decline: ``insufficient_funds`` is soft and every
    other code is hard. A 500 is unknown, because the charge may exist.

    Args:
        response (httpx.Response): The HTTP answer.

    Returns:
        ChargeResult: The outcome, charge id and decline code.
    """
    body = _json(response)

    if response.status_code == CREATED:
        if isinstance(body.get("id"), str) and body["id"]:
            return ChargeResult(AttemptOutcome.SUCCEEDED, transaction_id=body["id"])

        return ChargeResult(AttemptOutcome.UNKNOWN, message="malformed success answer")

    error = _error(response)

    if response.status_code == CARD_DECLINED:
        code = error.get("decline_code")
        code = code if isinstance(code, str) else None
        outcome = AttemptOutcome.SOFT_DECLINE if code in SOFT_DECLINE_CODES else AttemptOutcome.HARD_DECLINE

        return ChargeResult(outcome, decline_code=code, message=clip(error.get("message")))

    return ChargeResult(failure_outcome(response.status_code), message=clip(error.get("message")))


def refund_result(response: httpx.Response) -> RefundResult:
    """Map the answer of ``POST /refunds``.

    Args:
        response (httpx.Response): The HTTP answer.

    Returns:
        RefundResult: The outcome and the refund id.
    """
    body = _json(response)

    if response.status_code == CREATED:
        if isinstance(body.get("id"), str) and body["id"]:
            return RefundResult(AttemptOutcome.SUCCEEDED, refund_id=body["id"])

        return RefundResult(AttemptOutcome.UNKNOWN, message="malformed success answer")

    return RefundResult(
        failure_outcome(response.status_code), message=clip(_error(response).get("message"))
    )
