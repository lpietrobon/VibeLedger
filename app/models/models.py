import secrets
from datetime import datetime, date
from decimal import Decimal

from sqlalchemy import (
    String,
    DateTime,
    ForeignKey,
    Boolean,
    Numeric,
    Date,
    Text,
    Integer,
    UniqueConstraint,
    Index,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    plaid_item_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    institution_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    institution_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_token_encrypted: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    accounts = relationship("Account", back_populates="item")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    plaid_account_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    name: Mapped[str] = mapped_column(String(255))
    official_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mask: Mapped[str | None] = mapped_column(String(8), nullable=True)
    type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subtype: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nickname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    current_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    available_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(12), nullable=True)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    item = relationship("Item", back_populates="accounts")


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    plaid_transaction_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    name: Mapped[str] = mapped_column(String(255))
    merchant_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    plaid_category_primary: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pending: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    txn_hash: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    txn_occurrence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class DuplicateCorrection(Base):
    """A deliberate, reversible relationship between two imported records.

    Endpoint IDs are retained after source deletion so the audit record remains
    inspectable.  ``evidence_json`` stores provider identities and the source
    fingerprint needed to reattach a decision after an item is relinked.
    """

    __tablename__ = "duplicate_corrections"
    __table_args__ = (
        Index(
            "uq_duplicate_correction_canonical_active",
            "canonical_transaction_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "uq_duplicate_correction_duplicate_active",
            "duplicate_transaction_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_transaction_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    duplicate_transaction_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    invalidation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class TransactionAnnotation(Base):
    __tablename__ = "transaction_annotations"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), unique=True)
    user_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rule_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("category_rules.id"), nullable=True, index=True)
    rule_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_transfer_override: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    refund_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    refund_match_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id"), nullable=True, index=True
    )
    refund_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    merchant_name_override: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class AnnotationFingerprint(Base):
    __tablename__ = "annotation_fingerprints"
    __table_args__ = (
        UniqueConstraint("txn_hash", "txn_occurrence", name="uq_annotation_fingerprint"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    txn_hash: Mapped[str] = mapped_column(String(16), index=True)
    txn_occurrence: Mapped[int] = mapped_column(Integer)
    account_mask: Mapped[str | None] = mapped_column(String(8), nullable=True)
    txn_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    name: Mapped[str] = mapped_column(String(255))
    user_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    merchant_name_override: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_transfer_override: Mapped[bool] = mapped_column(Boolean, default=False)
    refund_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    applied_transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CategoryRule(Base):
    __tablename__ = "category_rules"
    __table_args__ = (
        Index("ix_category_rules_enabled_rank", "enabled", "rank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    description_regex: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_name_regex: Mapped[str | None] = mapped_column(String(255), nullable=True)
    min_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    assigned_category: Mapped[str] = mapped_column(String(128))
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class CategoryDecisionEvent(Base):
    __tablename__ = "category_decision_events"
    __table_args__ = (
        Index("ix_category_decision_events_transaction_changed_at", "transaction_id", "changed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    old_effective_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    new_effective_category: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(32))
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("category_rules.id"), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class TransferPair(Base):
    __tablename__ = "transfer_pairs"
    __table_args__ = (
        UniqueConstraint("txn_out_id", name="uq_transfer_out"),
        UniqueConstraint("txn_in_id", name="uq_transfer_in"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=lambda: secrets.randbits(52) + 1)
    txn_out_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    txn_in_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    detected_by: Mapped[str] = mapped_column(String(16), default="auto")
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    decision_evidence: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RejectedTransferPair(Base):
    """Memory of a pairing the user rejected.

    Detection is heuristic and will mis-pair unrelated transactions that share an
    amount. Without this, unpairing is futile: the next sync re-runs detection
    and recreates the identical pair. Rejection is per *combination* — either
    transaction may still pair with a different counterparty.
    """

    __tablename__ = "rejected_transfer_pairs"
    __table_args__ = (
        UniqueConstraint("txn_out_id", "txn_in_id", name="uq_rejected_transfer_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    txn_out_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    txn_in_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SyncState(Base):
    __tablename__ = "sync_state"

    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    cursor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    is_historical: Mapped[bool] = mapped_column(Boolean, default=False)
    added_count: Mapped[int] = mapped_column(Integer, default=0)
    modified_count: Mapped[int] = mapped_column(Integer, default=0)
    removed_count: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class ConnectSession(Base):
    __tablename__ = "connect_sessions"

    purpose: Mapped[str] = mapped_column(String(32), default="bank", server_default="bank")

    id: Mapped[int] = mapped_column(primary_key=True)
    session_token: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(String(128), default="default-user")
    status: Mapped[str] = mapped_column(String(32), default="created")
    plaid_item_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    link_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RecurringOverride(Base):
    """Manual status override for a detected recurring series, keyed by the
    deterministic merchant_key (see services/recurring_detector.merchant_key).
    'kept' forces active, 'canceled' forces inactive; absence means auto."""

    __tablename__ = "recurring_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    merchant_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32))  # 'kept' | 'canceled'
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class AccountBalanceSnapshot(Base):
    __tablename__ = "account_balance_snapshots"
    __table_args__ = (
        UniqueConstraint("account_id", "as_of_date", name="uq_balance_snapshot_account_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    as_of_date: Mapped[date] = mapped_column(Date, index=True)
    current_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    available_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    iso_currency_code: Mapped[str | None] = mapped_column(String(12), nullable=True)
    limit_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="accounts_get")
    pulled_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BalanceCheckpoint(Base):
    """Independent of the single daily chart snapshot, which may be overwritten."""
    __tablename__ = "balance_checkpoints"

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    account_type: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(12))
    opening_at: Mapped[datetime] = mapped_column(DateTime)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    opening_posted: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    latest_at: Mapped[datetime] = mapped_column(DateTime)


class InvestmentSecurity(Base):
    __tablename__ = 'investment_securities'
    security_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    raw_json: Mapped[str] = mapped_column(Text)


class InvestmentExposure(Base):
    __tablename__ = 'investment_exposures'
    security_id: Mapped[str] = mapped_column(ForeignKey('investment_securities.security_id'), primary_key=True)
    stocks: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    bonds: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    cash: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    other: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    unknown: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    source: Mapped[str] = mapped_column(String(255))
    as_of: Mapped[date] = mapped_column(Date)


class InvestmentHolding(Base):
    __tablename__ = 'investment_holdings'
    __table_args__ = (UniqueConstraint('account_id', 'security_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey('accounts.id'), index=True)
    security_id: Mapped[str] = mapped_column(ForeignKey('investment_securities.security_id'))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    value: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(12), nullable=True)
    raw_json: Mapped[str] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime)


class InvestmentActivity(Base):
    __tablename__ = 'investment_activity'
    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(128), unique=True)
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey('accounts.id'), index=True)
    security_id: Mapped[str | None] = mapped_column(ForeignKey('investment_securities.security_id'), nullable=True)
    date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    type: Mapped[str] = mapped_column(String(64))
    raw_json: Mapped[str] = mapped_column(Text)
    original_raw_json: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    is_removed: Mapped[bool] = mapped_column(Boolean, default=False)


class InvestmentValuation(Base):
    __tablename__ = 'investment_valuations'
    __table_args__ = (UniqueConstraint('account_id', 'as_of_date'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey('accounts.id'), index=True)
    as_of_date: Mapped[date] = mapped_column(Date)
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    value: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(12), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default='holdings_account_balance')
    raw_json: Mapped[str] = mapped_column(Text)
    original_raw_json: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)


class InvestmentActivityDecision(Base):
    """A reversible classification tied to a provider record revision."""
    __tablename__ = 'investment_activity_decisions'
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey('investment_activity.id'), index=True)
    activity_revision: Mapped[int] = mapped_column(Integer)
    classification: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InvestmentTransferDecision(Base):
    """A reversible decision about two provider activity records."""
    __tablename__ = 'investment_transfer_decisions'
    id: Mapped[int] = mapped_column(primary_key=True)
    outgoing_id: Mapped[int] = mapped_column(ForeignKey('investment_activity.id'), index=True)
    incoming_id: Mapped[int] = mapped_column(ForeignKey('investment_activity.id'), index=True)
    outgoing_revision: Mapped[int] = mapped_column(Integer)
    incoming_revision: Mapped[int] = mapped_column(Integer)
    outgoing_activity_decision_id: Mapped[int | None] = mapped_column(ForeignKey('investment_activity_decisions.id'), nullable=True)
    incoming_activity_decision_id: Mapped[int | None] = mapped_column(ForeignKey('investment_activity_decisions.id'), nullable=True)
    decision: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InvestmentActivityWindow(Base):
    """A successful provider request, not proof of complete history."""
    __tablename__ = 'investment_activity_windows'
    __table_args__ = (UniqueConstraint('account_id', 'start_date', 'end_date'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey('accounts.id'), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    observed_at: Mapped[datetime] = mapped_column(DateTime)


class InvestmentSyncState(Base):
    __tablename__ = 'investment_sync_state'
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), default='never')
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    window_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    window_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    account_ids_json: Mapped[str] = mapped_column(Text, default='[]')
