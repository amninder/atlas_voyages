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
        number (str): The card number.
        exp_month (int): Expiry month, 1 to 12.
        exp_year (int): Expiry year, four digits.
        cvc (str): The security code. It is sent once to the vendor and never stored.
    """

    number: str = dataclasses.field(repr=False)
    exp_month: int
    exp_year: int
    cvc: str = dataclasses.field(repr=False)


@dataclasses.dataclass(frozen=True)
class TokenResult:
    """The answer to a tokenize call.

    Attributes:
        outcome (AttemptOutcome): ``SUCCEEDED``, or the reason there is no token.
        token (str | None): The vendor's token alias. Only works at that vendor.
        brand (str | None): Detected card brand, when known.
        last4 (str | None): Last four digits of the card.
        message (str | None): The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    token: str | None = None
    brand: str | None = None
    last4: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether a token was issued.

        Returns:
            bool: Whether the outcome is ``succeeded``.
        """
        return self.outcome is AttemptOutcome.SUCCEEDED


@dataclasses.dataclass(frozen=True)
class ChargeResult:
    """The answer to a charge call.

    Attributes:
        outcome (AttemptOutcome): One of the six common outcomes, or ``UNAVAILABLE``.
        transaction_id (str | None): Stripely charge id or Adyenta ``pspReference``. Set when the
            vendor returned one, including for an Adyenta refusal.
        decline_code (str | None): The vendor's decline code for a decline.
        message (str | None): The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    transaction_id: str | None = None
    decline_code: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether the money was taken.

        Returns:
            bool: Whether the outcome is ``succeeded``.
        """
        return self.outcome is AttemptOutcome.SUCCEEDED


@dataclasses.dataclass(frozen=True)
class RefundResult:
    """The answer to a refund call.

    Attributes:
        outcome (AttemptOutcome): ``SUCCEEDED`` or the reason it failed. A refund is never declined.
        refund_id (str | None): Stripely refund id or the new Adyenta ``pspReference``.
        message (str | None): The vendor's text for a failure.
    """

    outcome: AttemptOutcome
    refund_id: str | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Return whether the money was returned.

        Returns:
            bool: Whether the outcome is ``succeeded``.
        """
        return self.outcome is AttemptOutcome.SUCCEEDED


class PspClient(t.Protocol):
    """What the gateway needs from a vendor.

    Attributes:
        code (str): The vendor's code, matching ``psp.code`` in the database.
        idempotent_charges (bool): Whether sending the same charge with the same ``idempotency_key``
            is safe after an ``UNKNOWN`` outcome. If not, an unknown charge must never be sent
            again.
    """

    code: str
    idempotent_charges: bool

    def tokenize(self, card: CardDetails) -> TokenResult:
        """Exchange card details for this vendor's token alias.

        Args:
            card (CardDetails): The card to tokenize.

        Returns:
            TokenResult: The outcome and, if it worked, the token.
        """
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
        """Charge a token. ``idempotency_key`` is ignored by vendors that have none.

        Args:
            token (str): The PSP's token for the card.
            amount_minor (int): The amount in minor units.
            currency (str): The ISO currency code.
            reference (str): The merchant's reference.
            idempotency_key (str): The gateway's key for this attempt.

        Returns:
            ChargeResult: The outcome and the PSP's transaction id.
        """
        ...

    def refund(self, *, transaction_id: str, amount_minor: int, currency: str) -> RefundResult:
        """Refund part or all of a charge. The amount is always explicit.

        Args:
            transaction_id (str): The PSP's id of the charge.
            amount_minor (int): The amount to refund, in minor units.
            currency (str): The ISO currency code.

        Returns:
            RefundResult: The outcome and the PSP's refund id.
        """
        ...

    def close(self) -> None:
        """Release the HTTP connections of a client that owns them."""
        ...
