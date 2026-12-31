"""Refunds of charges."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa

from atlas_voyages.constants.stripely import REFUND_PREFIX, STATUS_SUCCEEDED
from atlas_voyages.models.stripely import StripelyCharge, StripelyRefund

from .errors import InvalidRequestError
from .ids import new_id
from .settings import Context
from .uow import unit_of_work


def create_refund(
    ctx: Context, *, charge_id: str, amount: int | None = None
) -> dict[str, t.Any]:
    """Refund all or part of a charge.

    The charge row is locked while the refund is checked, so two refunds made at the
    same time cannot together refund more than the charge. An omitted ``amount``
    refunds what has not been refunded yet.

    Args:
        ctx (Context): Provides the clock.
        charge_id (str): The ``ch_...`` id to refund.
        amount (int | None): Minor units, at least 1, or ``None`` for the whole remainder.

    Returns:
        dict[str, Any]: The ``Refund`` object.

    Raises:
        InvalidRequestError: The charge does not exist, the amount is not positive, nothing is left
            to refund, or the amount is more than what is left.
    """
    with unit_of_work() as session:
        charge = session.scalar(
            sa.select(StripelyCharge).where(StripelyCharge.id == charge_id).with_for_update()
        )

        if charge is None:
            raise InvalidRequestError(f"No such charge: '{charge_id}'.")

        refunded = session.scalar(
            sa.select(sa.func.coalesce(sa.func.sum(StripelyRefund.amount), 0)).where(
                StripelyRefund.charge_id == charge.id
            )
        )
        remaining = charge.amount - refunded

        if amount is None:
            amount = remaining

        if amount < 1:
            raise InvalidRequestError("Charge has already been fully refunded.")

        if amount > remaining:
            raise InvalidRequestError(
                f"Refund amount ({amount}) is greater than the remaining "
                f"unrefunded amount ({remaining})."
            )

        refund = StripelyRefund(
            id=new_id(REFUND_PREFIX),
            charge_id=charge.id,
            amount=amount,
            status=STATUS_SUCCEEDED,
            created=int(ctx.now()),
        )
        session.add(refund)
        session.flush()

        return {
            "id": refund.id,
            "object": "refund",
            "charge": refund.charge_id,
            "status": refund.status,
            "amount": refund.amount,
            "created": refund.created,
        }
