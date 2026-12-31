"""Which PSPs can take a payment, and whether a PSP looks healthy."""

from __future__ import annotations

import datetime as dt

import sqlalchemy as sa
from sqlalchemy.orm import Session

from atlas_voyages.core.gateway.settings import Context, as_utc
from atlas_voyages.models import (
    PaymentMethodToken,
    Psp,
    PspCurrency,
    PspHealthCheck,
    PspRegion,
)
from atlas_voyages.models.enums import PspHealthStatus, Region


def latest_health(session: Session, psp_id: int) -> PspHealthCheck | None:
    """Return the newest health check of a PSP, or ``None`` if it has none."""
    return session.scalar(
        sa.select(PspHealthCheck)
        .where(PspHealthCheck.psp_id == psp_id)
        .order_by(PspHealthCheck.id.desc())
        .limit(1)
    )


def is_healthy(ctx: Context, check: PspHealthCheck | None) -> bool:
    """Say whether the latest health check allows traffic.

    A PSP is kept out only while its latest check says ``down`` and is recent. Once
    ``health_window_seconds`` have passed it gets traffic again, which is how a
    recovered PSP comes back without anyone resetting it.

    Args:
        ctx: Provides the clock and the window.
        check: The latest check, or ``None``.

    Returns:
        ``False`` only for a recent ``down`` check.
    """
    if check is None or check.status is not PspHealthStatus.DOWN:
        return True

    window = dt.timedelta(seconds=ctx.settings.health_window_seconds)
    return ctx.now() - as_utc(check.checked_at) >= window


def eligible_psps(
    session: Session,
    ctx: Context,
    *,
    region: Region,
    currency: str,
    payment_method_id: int,
) -> list[Psp]:
    """Return the PSPs that can take a payment, best first.

    A PSP qualifies when it is enabled, serves the region, accepts the currency, holds
    a token for this card and is not recently down. Soft-deleted rows never count.
    The order is ``priority`` (lower first), then id.

    Args:
        session: The session to query with.
        ctx: Provides the clock and the health window.
        region: The payment's region.
        currency: The payment's currency, uppercase.
        payment_method_id: The card being charged.

    Returns:
        The qualifying PSPs.
    """
    candidates = session.scalars(
        sa.select(Psp)
        .join(
            PaymentMethodToken,
            sa.and_(
                PaymentMethodToken.psp_id == Psp.id,
                PaymentMethodToken.payment_method_id == payment_method_id,
            ),
        )
        .where(
            Psp.is_enabled.is_(True),
            sa.exists().where(PspRegion.psp_id == Psp.id, PspRegion.region == region),
            sa.exists().where(PspCurrency.psp_id == Psp.id, PspCurrency.currency == currency),
        )
        .order_by(Psp.priority, Psp.id)
    ).all()

    return [psp for psp in candidates if is_healthy(ctx, latest_health(session, psp.id))]
