"""SOAP faults of the Adyenta service."""

from __future__ import annotations

AUTH_FAILURE = "010"
"""Fault code: bad credentials."""

VALIDATION_FAILURE = "702"
"""Fault code: the request is invalid."""

INTERNAL_ERROR = "905"
"""Fault code: internal error, the transaction may not have been processed."""


class AdyentaFault(Exception):
    """A SOAP Fault, answered with HTTP 500.

    Attributes:
        code: The three-digit Adyenta code, such as ``"702"``.
        message: The text after the code. It never contains card data.
        faultcode: ``"soap:Server"`` for system errors, ``"soap:Client"`` otherwise.
    """

    faultcode = "soap:Client"

    def __init__(self, code: str, message: str) -> None:
        """Store the code and message.

        Args:
            code (str): Adyenta fault code.
            message (str): Human-readable text.
        """
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message

    @property
    def faultstring(self) -> str:
        """Return the ``faultstring`` text: ``[<code>] <message>``.

        Returns:
            str: The text that goes into the SOAP fault, such as ``[702] message``.

        Example:
            >>> from atlas_voyages.core.adyenta.errors import ValidationFault
            >>> ValidationFault("amount is missing.").faultstring
            '[702] Request validation failed: amount is missing.'
        """
        return f"[{self.code}] {self.message}"


class AuthenticationFault(AdyentaFault):
    """Fault ``[010]``."""

    def __init__(self, message: str = "Authentication failure.") -> None:
        """Build the fault.

        Args:
            message (str): Text after the code.
        """
        super().__init__(AUTH_FAILURE, message)


class ValidationFault(AdyentaFault):
    """Fault ``[702]``."""

    def __init__(self, message: str) -> None:
        """Build the fault.

        Args:
            message (str): Text after the code, such as what was wrong with the request.
        """
        super().__init__(VALIDATION_FAILURE, f"Request validation failed: {message}")


class InternalFault(AdyentaFault):
    """Fault ``[905]``. Whether a transaction was created is unknown (in the sandbox it was not)."""

    faultcode = "soap:Server"

    def __init__(self) -> None:
        """Build the standard internal-error fault."""
        super().__init__(
            INTERNAL_ERROR, "Internal error \u2014 transaction may not have been processed"
        )
