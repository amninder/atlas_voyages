"""Turn Adyenta SOAP answers into common results. Pure functions, no I/O."""

from __future__ import annotations

import re

import httpx

from atlas_voyages.models.enums import AttemptOutcome

from ..http import clip
from ..types import ChargeResult, RefundResult, TokenResult
from .soap import Answer, MalformedAnswer, parse_answer

SOFT_REFUSAL_CODES = frozenset({"51", "05"})
"""Refusal codes another vendor might still accept: not enough balance, do not honour.

Any other refusal code, ``43`` (stolen card) included, is a hard decline.
"""

FAULT_OUTCOMES = {
    "010": AttemptOutcome.AUTH_ERROR,
    "702": AttemptOutcome.INVALID_REQUEST,
    "905": AttemptOutcome.UNKNOWN,
}
"""Fault code to outcome. An unlisted fault is ``UNKNOWN``: work may have started."""

_FAULT_CODE = re.compile(r"^\[(\d{3})\]")
_AUTHORISED = "AUTHORISED"
_REFUSED = "REFUSED"
_REFUNDED = "REFUNDED"
_RATE_LIMITED = 429
_SERVER_ERROR = 500


def _read(response: httpx.Response) -> Answer | None:
    """Parse the body, or return ``None`` if it is not a SOAP answer."""
    try:
        return parse_answer(response.text)
    except MalformedAnswer:
        return None


def _fault_outcome(answer: Answer) -> tuple[AttemptOutcome, str | None]:
    """Return the outcome and message of a fault."""
    match = _FAULT_CODE.match(answer.faultstring or "")
    outcome = FAULT_OUTCOMES.get(match.group(1) if match else "", AttemptOutcome.UNKNOWN)
    return outcome, clip(answer.faultstring)


def _unreadable_outcome(status: int) -> AttemptOutcome:
    """Outcome of an answer that is not SOAP: judged by its HTTP status only."""
    if status in (401, 403):
        return AttemptOutcome.AUTH_ERROR

    if status == _RATE_LIMITED:
        return AttemptOutcome.UNAVAILABLE

    if 400 <= status < _SERVER_ERROR:
        return AttemptOutcome.INVALID_REQUEST

    return AttemptOutcome.UNKNOWN


def _problem(response: httpx.Response, answer: Answer | None) -> tuple[AttemptOutcome, str | None]:
    """Outcome and message for any answer that is not the expected response."""
    if answer is None:
        return _unreadable_outcome(response.status_code), "unreadable answer"

    if answer.is_fault:
        return _fault_outcome(answer)

    return AttemptOutcome.UNKNOWN, "unexpected answer"


def token_result(response: httpx.Response, *, brand: str | None, last4: str | None) -> TokenResult:
    """Map ``CreateCardTokenResponse``.

    Adyenta answers with the token only, so brand and last4 come from the caller.

    Args:
        response (httpx.Response): The SOAP answer.
        brand (str | None): The card brand, known from the request.
        last4 (str | None): The last four digits, known from the request.

    Returns:
        TokenResult: The outcome, token and card details.
    """
    answer = _read(response)

    if answer and answer.name == "CreateCardTokenResponse" and answer.fields.get("cardToken"):
        return TokenResult(
            AttemptOutcome.SUCCEEDED, token=answer.fields["cardToken"], brand=brand, last4=last4
        )

    outcome, message = _problem(response, answer)
    return TokenResult(outcome, message=message)


def charge_result(response: httpx.Response) -> ChargeResult:
    """Map ``AuthoriseAndCaptureResponse``.

    A refusal is a normal HTTP 200 answer with its own ``pspReference``. A system
    fault ``[905]`` is ``UNKNOWN``, and Adyenta has no way to look the charge up.

    Args:
        response (httpx.Response): The SOAP answer.

    Returns:
        ChargeResult: The outcome, reference and decline code.
    """
    answer = _read(response)

    if answer and answer.name == "AuthoriseAndCaptureResponse":
        fields = answer.fields
        result = fields.get("resultCode")
        reference = fields.get("pspReference") or None

        if result == _AUTHORISED and reference:
            return ChargeResult(AttemptOutcome.SUCCEEDED, transaction_id=reference)

        if result == _REFUSED:
            code = fields.get("refusalCode") or None
            outcome = (
                AttemptOutcome.SOFT_DECLINE if code in SOFT_REFUSAL_CODES else AttemptOutcome.HARD_DECLINE
            )
            return ChargeResult(
                outcome,
                transaction_id=reference,
                decline_code=code,
                message=clip(fields.get("refusalReason")),
            )

    outcome, message = _problem(response, answer)
    return ChargeResult(outcome, message=message)


def refund_result(response: httpx.Response) -> RefundResult:
    """Map ``RefundTransactionResponse``. The ``pspReference`` is the refund's own.

    Args:
        response (httpx.Response): The SOAP answer.

    Returns:
        RefundResult: The outcome and the refund's new reference.
    """
    answer = _read(response)

    if (
        answer
        and answer.name == "RefundTransactionResponse"
        and answer.fields.get("resultCode") == _REFUNDED
        and answer.fields.get("pspReference")
    ):
        return RefundResult(AttemptOutcome.SUCCEEDED, refund_id=answer.fields["pspReference"])

    outcome, message = _problem(response, answer)
    return RefundResult(outcome, message=message)
