"""The common language of every vendor client.

Amounts are integer minor units and currencies are ISO 4217 codes in any case. Each
client writes them the way its vendor wants. Results never contain card data.
"""

from __future__ import annotations

import dataclasses
import typing as t

from atlas_voyages.models.enums import AttemptOutcome


@dataclasses.dataclass(frozen=True)
class CardDetails:
    """A card to tokenize. The number and the security code are hidden from ``repr``.

    Attributes:
        number: The card number.
        exp_month: Expiry month, 1 to 12.
        exp_year: Expiry year, four digits.
        cvc: The security code. It is sent once to the vendor and never stored.
    """

    number: str = dataclasses.field(repr=False)
    exp_month: int
    exp_year: int
    cvc: str = dataclasses.field(repr=False)


@dataclasses.dataclass(frozen=True)
class TokenResult:
    """The answer to a tokenize call.

    Attributes:
        outcome: ``SUCCEEDED``, or the reason there is no token.
        token: The vendor's token alias. Only works at that vendor.
        brand: Detected card brand, when known.
        last4: Last four digits of the card.
        message: The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    token: str | None = None
    brand: str | None = None
    last4: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether a token was issued."""
        return self.outcome is AttemptOutcome.SUCCEEDED


@dataclasses.dataclass(frozen=True)
class ChargeResult:
    """The answer to a charge call.

    Attributes:
        outcome: One of the six common outcomes, or ``UNAVAILABLE``.
        transaction_id: Stripely charge id or Adyenta ``pspReference``. Set when the
            vendor returned one, including for an Adyenta refusal.
        decline_code: The vendor's decline code for a decline.
        message: The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    transaction_id: str | None = None
    decline_code: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether the money was taken."""
        return self.outcome is AttemptOutcome.SUCCEEDED


@dataclasses.dataclass(frozen=True)
class RefundResult:
    """The answer to a refund call.

    Attributes:
        outcome: ``SUCCEEDED`` or the reason it failed. A refund is never declined.
        refund_id: Stripely refund id or the new Adyenta ``pspReference``.
        message: The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    refund_id: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether the money was returned."""
        return self.outcome is AttemptOutcome.SUCCEEDED


class PspClient(t.Protocol):
    """What the gateway needs from a vendor.

    Attributes:
        code: The vendor's code, matching ``psp.code`` in the database.
        idempotent_charges: Whether sending the same charge with the same
            ``idempotency_key`` is safe after an ``UNKNOWN`` outcome. If not, an
            unknown charge must never be sent again.
    """

    code: str
    idempotent_charges: bool

    def tokenize(self, card: CardDetails) -> TokenResult:
        """Exchange card details for this vendor's token alias."""
        ...

    def charge(
        self,
        *,
        token: str,
        amount_minor: int,
        currency: str,
        reference: str,
        idempotency_key: str,
    ) -> ChargeResult:
        """Charge a token. ``idempotency_key`` is ignored by vendors that have none."""
        ...

    def refund(self, *, transaction_id: str, amount_minor: int, currency: str) -> RefundResult:
        """Refund part or all of a charge. The amount is always explicit."""
        ...

    def close(self) -> None:
        """Release the HTTP connections of a client that owns them."""
        ...
