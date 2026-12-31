"""Payment service providers (PSPs), their currencies and availability checks."""

from __future__ import annotations

import datetime as dt
import typing as t

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core import Model, SoftDeleteMixin, active_unique_index
from .enums import PspHealthStatus, Region
from .mixins import BIG_ID, IdMixin, TimestampMixin, enum_type

if t.TYPE_CHECKING:
    from .payment import Payment, PaymentAttempt
    from .payment_method import PaymentMethodToken


class Psp(IdMixin, TimestampMixin, SoftDeleteMixin, Model):
    """A payment provider such as ``stripely`` or ``adyenta``.

    A lower ``priority`` is tried first when the caller does not name a PSP.
    """

    __soft_delete_cascade__ = ("tokens",)
    __table_args__ = (active_unique_index("uq_psp_code_active", "code"),)

    code: Mapped[str] = mapped_column(sa.String(32))
    name: Mapped[str] = mapped_column(sa.String(120))
    is_enabled: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.true())
    priority: Mapped[int] = mapped_column(sa.Integer, server_default="100")

    currencies: Mapped[list[PspCurrency]] = relationship(
        back_populates="psp", cascade="all, delete-orphan", passive_deletes=True
    )
    regions: Mapped[list[PspRegion]] = relationship(
        back_populates="psp", cascade="all, delete-orphan", passive_deletes=True
    )
    health_checks: Mapped[list[PspHealthCheck]] = relationship(
        back_populates="psp", cascade="all, delete-orphan", passive_deletes=True
    )
    tokens: Mapped[list[PaymentMethodToken]] = relationship(
        back_populates="psp", cascade="all, delete-orphan", passive_deletes=True
    )
    attempts: Mapped[list[PaymentAttempt]] = relationship(
        back_populates="psp", passive_deletes=True
    )
    requested_payments: Mapped[list[Payment]] = relationship(
        back_populates="requested_psp", passive_deletes=True
    )


class PspCurrency(Model):
    """A currency a PSP accepts. It filters which PSPs are available for a payment."""

    psp_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="CASCADE"), primary_key=True
    )
    currency: Mapped[str] = mapped_column(sa.String(3), primary_key=True)

    psp: Mapped[Psp] = relationship(back_populates="currencies")


class PspRegion(Model):
    """A region a PSP serves. A payment is only routed to PSPs that serve its region."""

    psp_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="CASCADE"), primary_key=True
    )
    region: Mapped[Region] = mapped_column(enum_type(Region), primary_key=True)

    psp: Mapped[Psp] = relationship(back_populates="regions")


class PspHealthCheck(IdMixin, Model):
    """One availability probe or observed outcome for a PSP."""

    psp_id: Mapped[int] = mapped_column(
        BIG_ID, sa.ForeignKey("psp.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[PspHealthStatus] = mapped_column(enum_type(PspHealthStatus))
    latency_ms: Mapped[int | None]
    error_message: Mapped[str | None] = mapped_column(sa.Text)
    checked_at: Mapped[dt.datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    psp: Mapped[Psp] = relationship(back_populates="health_checks")
