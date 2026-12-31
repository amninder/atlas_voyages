"""Create the gateway schema.

Revision ID: 0001
Revises: none (first revision)
Create Date: 2026-12-31 14:48:07.798604
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the tables and indexes."""
    op.create_table(
        "payment_method",
        sa.Column("brand", sa.String(length=32), nullable=False),
        sa.Column("last4", sa.String(length=4), nullable=False),
        sa.Column("exp_month", sa.SmallInteger(), nullable=False),
        sa.Column("exp_year", sa.SmallInteger(), nullable=False),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_method")),
    )
    op.create_index(
        op.f("ix_payment_method_deleted_at"),
        "payment_method",
        ["deleted_at"],
        unique=False,
    )
    op.create_table(
        "psp",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="100", nullable=False),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_psp")),
    )
    op.create_index(op.f("ix_psp_deleted_at"), "psp", ["deleted_at"], unique=False)
    op.create_index(
        "uq_psp_code_active",
        "psp",
        ["code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "payment",
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("merchant_reference", sa.String(length=128), nullable=False),
        sa.Column(
            "region",
            sa.Enum(
                "us", "eu", "east_asia", name="region", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.Column(
            "payment_method_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "requested_psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "allow_fallback", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "succeeded",
                "failed",
                "expired",
                "needs_reconciliation",
                "partially_refunded",
                "refunded",
                name="paymentstatus",
                native_enum=False,
                length=32,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount_minor > 0", name=op.f("ck_payment_amount_positive")),
        sa.ForeignKeyConstraint(
            ["payment_method_id"],
            ["payment_method.id"],
            name=op.f("fk_payment_payment_method_id_payment_method"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["requested_psp_id"],
            ["psp.id"],
            name=op.f("fk_payment_requested_psp_id_psp"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_payment_idempotency_key")),
    )
    op.create_index(
        op.f("ix_payment_deleted_at"), "payment", ["deleted_at"], unique=False
    )
    op.create_index(
        op.f("ix_payment_merchant_reference"),
        "payment",
        ["merchant_reference"],
        unique=False,
    )
    op.create_index(
        op.f("ix_payment_payment_method_id"),
        "payment",
        ["payment_method_id"],
        unique=False,
    )
    op.create_index(op.f("ix_payment_region"), "payment", ["region"], unique=False)
    op.create_index(
        op.f("ix_payment_requested_psp_id"),
        "payment",
        ["requested_psp_id"],
        unique=False,
    )
    op.create_index(op.f("ix_payment_status"), "payment", ["status"], unique=False)
    op.create_table(
        "payment_method_token",
        sa.Column(
            "payment_method_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("token", sa.String(length=255), nullable=False),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["payment_method_id"],
            ["payment_method.id"],
            name=op.f("fk_payment_method_token_payment_method_id_payment_method"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_payment_method_token_psp_id_psp"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_method_token")),
    )
    op.create_index(
        op.f("ix_payment_method_token_deleted_at"),
        "payment_method_token",
        ["deleted_at"],
        unique=False,
    )
    op.create_index(
        "uq_payment_method_token_method_psp_active",
        "payment_method_token",
        ["payment_method_id", "psp_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_payment_method_token_psp_token_active",
        "payment_method_token",
        ["psp_id", "token"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "psp_currency",
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_psp_currency_psp_id_psp"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("psp_id", "currency", name=op.f("pk_psp_currency")),
    )
    op.create_table(
        "psp_health_check",
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "up",
                "degraded",
                "down",
                name="psphealthstatus",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "checked_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_psp_health_check_psp_id_psp"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_psp_health_check")),
    )
    op.create_index(
        op.f("ix_psp_health_check_psp_id"), "psp_health_check", ["psp_id"], unique=False
    )
    op.create_table(
        "psp_region",
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "region",
            sa.Enum(
                "us", "eu", "east_asia", name="region", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_psp_region_psp_id_psp"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("psp_id", "region", name=op.f("pk_psp_region")),
    )
    op.create_table(
        "payment_attempt",
        sa.Column(
            "payment_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "payment_method_token_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(
                "succeeded",
                "soft_decline",
                "hard_decline",
                "invalid_request",
                "auth_error",
                "unknown",
                "unavailable",
                name="attemptoutcome",
                native_enum=False,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("psp_transaction_id", sa.String(length=128), nullable=True),
        sa.Column("decline_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payment.id"],
            name=op.f("fk_payment_attempt_payment_id_payment"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["payment_method_token_id"],
            ["payment_method_token.id"],
            name=op.f(
                "fk_payment_attempt_payment_method_token_id_payment_method_token"
            ),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_payment_attempt_psp_id_psp"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_attempt")),
        sa.UniqueConstraint(
            "payment_id", "sequence", name=op.f("uq_payment_attempt_payment_id")
        ),
        sa.UniqueConstraint(
            "psp_id", "idempotency_key", name=op.f("uq_payment_attempt_psp_id")
        ),
    )
    op.create_index(
        op.f("ix_payment_attempt_deleted_at"),
        "payment_attempt",
        ["deleted_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_payment_attempt_payment_method_token_id"),
        "payment_attempt",
        ["payment_method_token_id"],
        unique=False,
    )
    op.create_table(
        "refund",
        sa.Column(
            "payment_attempt_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "succeeded",
                "failed",
                "unknown",
                name="refundstatus",
                native_enum=False,
                length=32,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("psp_refund_id", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["payment_attempt_id"],
            ["payment_attempt.id"],
            name=op.f("fk_refund_payment_attempt_id_payment_attempt"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_refund_idempotency_key")),
    )
    op.create_index(
        op.f("ix_refund_deleted_at"), "refund", ["deleted_at"], unique=False
    )
    op.create_index(
        op.f("ix_refund_payment_attempt_id"),
        "refund",
        ["payment_attempt_id"],
        unique=False,
    )
    op.create_table(
        "ledger_entry",
        sa.Column(
            "entry_type",
            sa.Enum(
                "charge",
                "refund",
                "fee",
                name="ledgerentrytype",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("psp_code", sa.String(length=32), nullable=False),
        sa.Column(
            "psp_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "payment_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "payment_attempt_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "refund_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=True,
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.CheckConstraint(
            "(entry_type = 'charge' AND amount_minor > 0) OR (entry_type IN ('refund', 'fee') AND amount_minor < 0)",
            name=op.f("ck_ledger_entry_sign_matches_type"),
        ),
        sa.ForeignKeyConstraint(
            ["payment_attempt_id"],
            ["payment_attempt.id"],
            name=op.f("fk_ledger_entry_payment_attempt_id_payment_attempt"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payment.id"],
            name=op.f("fk_ledger_entry_payment_id_payment"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["psp_id"],
            ["psp.id"],
            name=op.f("fk_ledger_entry_psp_id_psp"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["refund.id"],
            name=op.f("fk_ledger_entry_refund_id_refund"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_entry")),
        sa.UniqueConstraint(
            "refund_id", "entry_type", name=op.f("uq_ledger_entry_refund_id")
        ),
    )
    op.create_index(
        op.f("ix_ledger_entry_currency"), "ledger_entry", ["currency"], unique=False
    )
    op.create_index(
        op.f("ix_ledger_entry_occurred_at"),
        "ledger_entry",
        ["occurred_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ledger_entry_payment_id"), "ledger_entry", ["payment_id"], unique=False
    )
    op.create_index(
        op.f("ix_ledger_entry_psp_code"), "ledger_entry", ["psp_code"], unique=False
    )
    op.create_index(
        "uq_ledger_entry_one_charge_per_attempt",
        "ledger_entry",
        ["payment_attempt_id"],
        unique=True,
        postgresql_where=sa.text("entry_type = 'charge'"),
        sqlite_where=sa.text("entry_type = 'charge'"),
    )


def downgrade() -> None:
    """Drop the tables and indexes, children first."""
    op.drop_index(
        "uq_ledger_entry_one_charge_per_attempt",
        table_name="ledger_entry",
        postgresql_where=sa.text("entry_type = 'charge'"),
        sqlite_where=sa.text("entry_type = 'charge'"),
    )
    op.drop_index(op.f("ix_ledger_entry_psp_code"), table_name="ledger_entry")
    op.drop_index(op.f("ix_ledger_entry_payment_id"), table_name="ledger_entry")
    op.drop_index(op.f("ix_ledger_entry_occurred_at"), table_name="ledger_entry")
    op.drop_index(op.f("ix_ledger_entry_currency"), table_name="ledger_entry")
    op.drop_table("ledger_entry")
    op.drop_index(op.f("ix_refund_payment_attempt_id"), table_name="refund")
    op.drop_index(op.f("ix_refund_deleted_at"), table_name="refund")
    op.drop_table("refund")
    op.drop_index(
        op.f("ix_payment_attempt_payment_method_token_id"), table_name="payment_attempt"
    )
    op.drop_index(op.f("ix_payment_attempt_deleted_at"), table_name="payment_attempt")
    op.drop_table("payment_attempt")
    op.drop_table("psp_region")
    op.drop_index(op.f("ix_psp_health_check_psp_id"), table_name="psp_health_check")
    op.drop_table("psp_health_check")
    op.drop_table("psp_currency")
    op.drop_index(
        "uq_payment_method_token_psp_token_active",
        table_name="payment_method_token",
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index(
        "uq_payment_method_token_method_psp_active",
        table_name="payment_method_token",
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index(
        op.f("ix_payment_method_token_deleted_at"), table_name="payment_method_token"
    )
    op.drop_table("payment_method_token")
    op.drop_index(op.f("ix_payment_status"), table_name="payment")
    op.drop_index(op.f("ix_payment_requested_psp_id"), table_name="payment")
    op.drop_index(op.f("ix_payment_region"), table_name="payment")
    op.drop_index(op.f("ix_payment_payment_method_id"), table_name="payment")
    op.drop_index(op.f("ix_payment_merchant_reference"), table_name="payment")
    op.drop_index(op.f("ix_payment_deleted_at"), table_name="payment")
    op.drop_table("payment")
    op.drop_index(
        "uq_psp_code_active",
        table_name="psp",
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index(op.f("ix_psp_deleted_at"), table_name="psp")
    op.drop_table("psp")
    op.drop_index(op.f("ix_payment_method_deleted_at"), table_name="payment_method")
    op.drop_table("payment_method")
