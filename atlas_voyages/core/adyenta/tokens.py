"""``CreateCardToken``: tokenization.

The checks and the protection of the card number are shared with the other sandbox
processors, see :mod:`atlas_voyages.core.sandbox.cards`. Tokenization succeeds even
for test cards that are refused later, and tokens are reusable.
"""

from __future__ import annotations

from atlas_voyages.core.sandbox.cards import InvalidCardError, prepare_card
from atlas_voyages.core.sandbox.uow import unit_of_work
from atlas_voyages.models.adyenta import AdyentaToken

from .errors import ValidationFault
from .ids import new_card_token
from .settings import Context


def _int(value: object, name: str) -> int:
    """Read a month or year given as digits, such as ``"08"``."""
    if not isinstance(value, str) or not value.isascii() or not value.isdigit():
        raise ValidationFault(f"{name} must be digits.")

    return int(value)


def create_card_token(
    ctx: Context, *, merchant_account: str, card: dict[str, object]
) -> dict[str, str]:
    """Tokenize a card.

    Args:
        ctx (Context): Provides the clock, the encryption key and the fingerprint secret.
        merchant_account (str): The ``merchantAccount`` element. Only checked for presence.
        card (dict[str, object]): The ``card`` element as a dict: ``number``, ``expiryMonth``,
            ``expiryYear`` and ``cvc``.

    Returns:
        dict[str, str]: ``{"cardToken": "ADYC-..."}``.

    Raises:
        ValidationFault: A field is missing, or the card fails the checks of
            :func:`~atlas_voyages.core.sandbox.cards.prepare_card`.

    Example:
        >>> from atlas_voyages.core.adyenta.tokens import create_card_token
        >>> card_fields = {"number": "4242424242424242", "expiryMonth": "8", "expiryYear": "2029", "cvc": "123"}
        >>> create_card_token(adyenta_ctx, merchant_account="AtlasVoyages", card=card_fields)["cardToken"][:5]
        'ADYC-'
    """
    if not merchant_account:
        raise ValidationFault("merchantAccount is required.")

    if not isinstance(card, dict):
        raise ValidationFault("card is required.")

    fields = {name: card.get(name) for name in ("number", "expiryMonth", "expiryYear", "cvc")}

    if not all(isinstance(value, str) and value for value in fields.values()):
        raise ValidationFault("card must have number, expiryMonth, expiryYear and cvc.")

    token_id = new_card_token()
    now = int(ctx.now())

    try:
        prepared = prepare_card(
            number=fields["number"],
            exp_month=_int(fields["expiryMonth"], "expiryMonth"),
            exp_year=_int(fields["expiryYear"], "expiryYear"),
            cvc=fields["cvc"],
            now=now,
            encryption_key=ctx.settings.encryption_key,
            fingerprint_secret=ctx.settings.fingerprint_secret,
            token_id=token_id,
        )
    except InvalidCardError as error:
        raise ValidationFault(str(error)) from None

    with unit_of_work() as session:
        session.add(
            AdyentaToken(
                id=token_id,
                brand=prepared.brand,
                last4=prepared.last4,
                exp_month=prepared.exp_month,
                exp_year=prepared.exp_year,
                fingerprint=prepared.fingerprint,
                behavior=prepared.behavior,
                pan_ciphertext=prepared.ciphertext,
                pan_nonce=prepared.nonce,
                created=now,
            )
        )

    return {"cardToken": token_id}
