"""Errors of the integration layer.

Vendor and network problems are never raised to the caller. They are turned into
results. Only mistakes in how a client is set up raise.
"""

from __future__ import annotations

from atlas_voyages.models.enums import AttemptOutcome


class ConfigurationError(Exception):
    """A client cannot be built because a setting is missing. The message names the setting."""


class TransportFailure(Exception):
    """The HTTP call itself failed. Internal: clients turn it into a result.

    Attributes:
        outcome: ``UNAVAILABLE`` when the request certainly never reached the vendor, ``UNKNOWN``
            when it may have.
        message: A short description with no request data in it.
    """

    def __init__(self, outcome: AttemptOutcome, message: str) -> None:
        """Store the outcome and message.

        Args:
            outcome (AttemptOutcome): What the failure means for the payment.
            message (str): A short description.
        """
        super().__init__(message)
        self.outcome = outcome
        self.message = message
