"""Money reports, computed from the ledger only."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any

import sqlalchemy as sa

from atlas_voyages.core.gateway.errors import InvalidRequest
from atlas_voyages.core.gateway.settings import Context
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.models import LedgerEntry, Payment, Refund
from atlas_voyages.models.enums import LedgerEntryType, PaymentStatus, RefundStatus

MAX_DAYS = 366


def net_report(ctx: Context, start: dt.date | None = None, end: dt.date | None = None) -> dict[str, Any]:
    """Report what was taken, refunded and kept, per currency and per PSP.

    Days are UTC. ``end`` is included. Net is charges minus refunds and leaves out
    vendor fees. Currencies are never added together.

    Args:
        ctx (Context): Provides the clock.
        start (datetime.date | None): First day. Defaults to today.
        end (datetime.date | None): Last day. Defaults to ``start``.

    Returns:
        dict[str, Any]: ``from``, ``to``, ``totals`` (per currency), ``by_psp`` (per PSP and
            currency) and ``unsettled``: money whose outcome is not in the ledger yet.

    Raises:
        InvalidRequest: ``end`` is before ``start`` or the range is over 366 days.

    Example:
        >>> from atlas_voyages.core.payments.service import PaymentRequest, create_payment
        >>> from atlas_voyages.models.enums import Region
        >>> request = PaymentRequest(
        ...     idempotency_key="bkg-1",
        ...     payment_method_id=method_id,
        ...     amount_minor=1050,
        ...     currency="USD",
        ...     region=Region.US,
        ...     merchant_reference="BKG-1",
        ... )
        >>> payment, _ = create_payment(ctx, request)
        >>> from atlas_voyages.core.refunds.service import RefundRequest, create_refund
        >>> _ = create_refund(ctx, RefundRequest(payment["id"], "refund-1", 400))
        >>> from atlas_voyages.core.reports.service import net_report
        >>> report = net_report(ctx)
        >>> usd = report["totals"][0]
        >>> usd["currency"], usd["charges_minor"], usd["refunds_minor"], usd["net_minor"]
        ('USD', 1050, 400, 650)
        >>> [(line["psp"], line["net_minor"]) for line in report["by_psp"]]
        [('stripely', 650)]
        >>> report["unsettled"]["payments_needing_reconciliation"]
        []
    """
    start = start or ctx.now().date()
    end = end or start

    if end < start:
        raise InvalidRequest("'to' must not be before 'from'.")

    if (end - start).days >= MAX_DAYS:
        raise InvalidRequest(f"The range is at most {MAX_DAYS} days.")

    low = dt.datetime.combine(start, dt.time.min, tzinfo=dt.UTC)
    high = dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, tzinfo=dt.UTC)

    with unit_of_work() as session:
        rows = session.execute(
            sa.select(
                LedgerEntry.psp_code,
                LedgerEntry.currency,
                LedgerEntry.entry_type,
                sa.func.sum(LedgerEntry.amount_minor),
                sa.func.count(),
            )
            .where(LedgerEntry.occurred_at >= low, LedgerEntry.occurred_at < high)
            .group_by(LedgerEntry.psp_code, LedgerEntry.currency, LedgerEntry.entry_type)
        ).all()
        unsettled = _unsettled(session, low, high)

    by_psp: dict[tuple[str, str], dict[str, int]] = defaultdict(_empty)
    totals: dict[str, dict[str, int]] = defaultdict(_empty)

    for psp, currency, kind, amount, count in rows:
        for bucket in (by_psp[(psp, currency)], totals[currency]):
            _add(bucket, kind, int(amount), int(count))

    return {
        "from": start,
        "to": end,
        "totals": [{"currency": c, **_finish(v)} for c, v in sorted(totals.items())],
        "by_psp": [{"psp": p, "currency": c, **_finish(v)} for (p, c), v in sorted(by_psp.items())],
        "unsettled": unsettled,
    }


def _empty() -> dict[str, int]:
    return dict.fromkeys(("charges", "refunds", "fees", "charge_count", "refund_count"), 0)


def _add(bucket: dict[str, int], kind: LedgerEntryType, amount: int, count: int) -> None:
    if kind is LedgerEntryType.CHARGE:
        bucket["charges"] += amount
        bucket["charge_count"] += count
    elif kind is LedgerEntryType.REFUND:
        bucket["refunds"] += -amount
        bucket["refund_count"] += count
    else:
        bucket["fees"] += -amount


def _finish(bucket: dict[str, int]) -> dict[str, int]:
    return {
        "charges_minor": bucket["charges"],
        "refunds_minor": bucket["refunds"],
        "net_minor": bucket["charges"] - bucket["refunds"],
        "fees_minor": bucket["fees"],
        "charge_count": bucket["charge_count"],
        "refund_count": bucket["refund_count"],
    }


def _unsettled(session: Any, low: dt.datetime, high: dt.datetime) -> dict[str, list[dict[str, Any]]]:
    """Payments and refunds created in the range whose money state is unresolved."""

    def group(model: Any, status_column: Any, status: Any) -> list[dict[str, Any]]:
        """Count one kind of unsettled row per currency.

        Args:
            model (Any): The table to count.
            status_column (Any): Its status column.
            status (Any): The status that means unsettled.

        Returns:
            list[dict[str, Any]]: Count and amount per currency.
        """
        rows = session.execute(
            sa.select(model.currency, sa.func.count(), sa.func.sum(model.amount_minor))
            .where(status_column == status, model.created_at >= low, model.created_at < high)
            .group_by(model.currency)
            .order_by(model.currency)
        ).all()
        return [{"currency": c, "count": int(n), "amount_minor": int(a)} for c, n, a in rows]

    return {
        "payments_needing_reconciliation": group(Payment, Payment.status, PaymentStatus.NEEDS_RECONCILIATION),
        "refunds_unknown": group(Refund, Refund.status, RefundStatus.UNKNOWN),
    }
