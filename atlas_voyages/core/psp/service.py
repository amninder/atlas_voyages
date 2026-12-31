"""Look at the PSPs: what exists, what each serves and which are available now."""

from __future__ import annotations

import typing as t

import sqlalchemy as sa

from atlas_voyages.core.gateway.settings import Context, as_utc
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.models import Psp

from .selection import is_healthy, latest_health


def list_psps(ctx: Context) -> list[dict[str, t.Any]]:
    """Return every PSP with its settings and its current availability.

    ``available`` is true when the PSP is enabled, has a client configured and its
    latest health check does not keep it out. Availability is learned from real traffic:
    a connection failure marks a PSP ``down`` for ``health_window_seconds``.

    Args:
        ctx (Context): Provides the clients, the clock and the health window.

    Returns:
        One dict per PSP, by priority: ``code``, ``name``, ``enabled``, ``priority``,
            ``currencies``, ``regions``, ``available`` and ``health``.

    Example:
        >>> from atlas_voyages.core.psp.service import list_psps
        >>> [(p["code"], p["priority"], p["available"]) for p in list_psps(ctx)]
        [('stripely', 10, True), ('adyenta', 20, True)]
        >>> list_psps(ctx)[0]["currencies"]
        ['GBP', 'USD']
    """
    with unit_of_work() as session:
        result = []

        for psp in session.scalars(sa.select(Psp).order_by(Psp.priority, Psp.id)):
            check = latest_health(session, psp.id)
            configured = psp.code in ctx.clients
            result.append(
                {
                    "code": psp.code,
                    "name": psp.name,
                    "enabled": psp.is_enabled,
                    "priority": psp.priority,
                    "currencies": sorted(c.currency for c in psp.currencies),
                    "regions": sorted(r.region.value for r in psp.regions),
                    "configured": configured,
                    "available": psp.is_enabled and configured and is_healthy(ctx, check),
                    "health": {
                        "status": check.status.value,
                        "checked_at": as_utc(check.checked_at),
                        "latency_ms": check.latency_ms,
                    }
                    if check
                    else None,
                }
            )

        return result
