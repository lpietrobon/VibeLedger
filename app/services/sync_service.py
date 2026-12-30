from decimal import Decimal
import json
import logging
from datetime import date, timedelta

from sqlalchemy import inspect, or_
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.models import (
    Account,
    AccountBalanceSnapshot,
    AnnotationFingerprint,
    CategoryDecisionEvent,
    Item,
    RejectedTransferPair,
    SyncRun,
    SyncState,
    Transaction,
    TransactionAnnotation,
    TransferPair,
)
from app.services.balance_reconciliation import observe
from app.services.data_health import check_membership
from app.services.plaid_client import PlaidClient
from app.services.account_domain import is_spending_account
from app.services.refund_detector import _plaid_refund_code, classify_refunds
from app.services.duplicate_corrections import (
    mark_invalidated,
    payload_currency,
    reapply_relinked,
    transaction_currency,
)
from app.services.security import decrypt_token
from app.services.transfer_detector import _provider_detail, clear_auto_pairs, detect_candidates
from app.services.txn_fingerprint import compute_txn_hash

logger = logging.getLogger(__name__)


class SyncInProgressError(Exception):
    pass


def finalize_import(db: Session) -> None:
    """Run inside the source batch savepoint. Never commit a partial projection."""
    db.flush()
    # Re-evaluate all machine decisions, including ties arriving on another item.
    # A confirmed suggestion retains detected_by=auto and is a human decision.
    db.query(TransferPair).filter_by(detected_by="auto_confirmed").delete()
    clear_auto_pairs(db, commit=False)
    classify_refunds(db, commit=False)
    detect_candidates(db, commit=False)
    db.flush()
    # Unit-test databases created without startup patches have no reporting view.
    if "effective_transactions" in inspect(db.connection()).get_view_names() and check_membership(db):
        raise ValueError("Invalid transfer membership or contribution")


class SyncService:
    def __init__(self, client: PlaidClient | None = None):
        self.client = client or PlaidClient()

    def _guard_in_progress(self, db: Session, item_id: int) -> Item:
        """Resolve the item, recover stale (>30min) runs, and reject concurrent syncs.

        Shared pre-flight for both ongoing and historical sync. Returns the Item.
        """
        item = db.query(Item).filter(Item.id == item_id).first()
        if not item:
            raise ValueError("item not found")

        if item.status in ("unlink_pending", "remote_removed"):
            raise ValueError("Item removal pending")

        # Recover stale runs (stuck > 30 minutes)
        stale_cutoff = utcnow() - timedelta(minutes=30)
        stale_runs = (
            db.query(SyncRun)
            .filter(SyncRun.item_id == item_id, SyncRun.status == "running", SyncRun.started_at < stale_cutoff)
            .all()
        )
        for stale in stale_runs:
            stale.status = "error"
            stale.finished_at = utcnow()
            stale.error_summary = "marked stale: exceeded 30-minute timeout"
            logger.warning("Marked stale SyncRun %d for item %d", stale.id, item_id)
        if stale_runs:
            db.flush()

        in_progress = (
            db.query(SyncRun)
            .filter(SyncRun.item_id == item_id, SyncRun.status == "running")
            .first()
        )
        if in_progress:
            raise SyncInProgressError("sync already running for this item")

        return item

    def sync_item(self, db: Session, item_id: int) -> dict:
        item = self._guard_in_progress(db, item_id)

        state = db.query(SyncState).filter(SyncState.item_id == item_id).first()
        if not state:
            state = SyncState(item_id=item_id, cursor=None)
            db.add(state)
            db.flush()

        run = SyncRun(item_id=item_id, status="running")
        db.add(run)
        db.flush()

        try:
            # The failure record must survive, but a failed batch must not commit
            # fresh balances or partially imported rows with an unchanged cursor.
            with db.begin_nested():
                access_token = decrypt_token(item.access_token_encrypted)
                observed = self._refresh_accounts_and_snapshots(db, item_id, access_token)
                data = self.client.sync_transactions(access_token, state.cursor)
                added_count, modified_count, removed_count = self._apply_changes(db, item_id, data)
                finalize_import(db)
                observe(db, item_id, observed, data.get("history_complete") is True)
        except Exception as exc:
            now = utcnow()
            run.status = "error"
            run.finished_at = now
            run.error_summary = f"{type(exc).__name__}: {exc}"[:500]

            state.last_sync_at = now
            state.last_error_code = type(exc).__name__
            state.last_error_message = str(exc)[:1000]
            state.consecutive_failures = (state.consecutive_failures or 0) + 1

            db.commit()
            raise

        now = utcnow()
        state.cursor = data.get("next_cursor")
        state.last_sync_at = now
        state.last_success_at = now
        state.last_error_code = None
        state.last_error_message = None
        state.consecutive_failures = 0

        run.status = "success"
        run.added_count = added_count
        run.modified_count = modified_count
        run.removed_count = removed_count
        run.finished_at = now

        db.commit()

        return {
            "status": "success",
            "added": added_count,
            "modified": modified_count,
            "removed": removed_count,
            "cursor": state.cursor,
        }

    def sync_item_historical(self, db: Session, item_id: int, start_date: date, end_date: date) -> dict:
        item = self._guard_in_progress(db, item_id)

        run = SyncRun(item_id=item_id, status="running", is_historical=True)
        db.add(run)
        db.flush()

        try:
            with db.begin_nested():
                access_token = decrypt_token(item.access_token_encrypted)
                self._refresh_accounts_and_snapshots(db, item_id, access_token)
                data = self.client.get_historical_transactions(access_token, start_date, end_date)
                added_count, modified_count, removed_count = self._apply_changes(db, item_id, {"added": data})
                # Historical sync is also the relink path. Reattach only when
                # both provider identities resolve uniquely and still satisfy
                # the immutable duplicate contract.
                reapply_relinked(db)
                finalize_import(db)
                # Imported history changes the opening ledger population.
                observe(db, item_id, set(), False)
        except Exception as exc:
            now = utcnow()
            run.status = "error"
            run.finished_at = now
            run.error_summary = f"{type(exc).__name__}: {exc}"[:500]

            # Note: For historical syncs, we don't update SyncState last_sync_at/cursor.
            # This is because historical sync is additive, not a replacement for ongoing sync.

            db.commit()
            raise

        now = utcnow()
        # Note: For historical syncs, we don't update SyncState last_sync_at/cursor.
        # This is because historical sync is additive, not a replacement for ongoing sync.

        run.status = "success"
        run.added_count = added_count
        run.modified_count = modified_count
        run.removed_count = removed_count
        run.finished_at = now

        db.commit()

        return {
            "status": "success",
            "added": added_count,
            "modified": modified_count,
            "removed": removed_count,
        }


    def _refresh_accounts_and_snapshots(self, db: Session, item_id: int, access_token: str) -> set[int]:
        observed = set()
        accounts = self.client.get_accounts(access_token)
        today = date.today()
        for a in accounts:
            existing = db.query(Account).filter(Account.plaid_account_id == a["account_id"]).first()
            if not existing:
                existing = Account(
                    plaid_account_id=a["account_id"],
                    item_id=item_id,
                    name=a.get("name") or "Account",
                )
                db.add(existing)
                db.flush()
            elif existing.item_id != item_id:
                raise ValueError("account belongs to a different linked item")

            new_currency = a.get("iso_currency_code")
            if existing.id and (existing.currency or "").upper() != (new_currency or "").upper():
                self._clear_account_transfer_reconciliation(db, existing.id)

            existing.item_id = item_id
            existing.name = a.get("name") or existing.name
            existing.official_name = a.get("official_name")
            existing.mask = a.get("mask")
            existing.type = a.get("type")
            existing.subtype = a.get("subtype")
            existing.current_balance = a.get("current_balance")
            existing.available_balance = a.get("available_balance")
            existing.currency = new_currency
            existing.credit_limit = a.get("limit")

            snap = (
                db.query(AccountBalanceSnapshot)
                .filter(
                    AccountBalanceSnapshot.account_id == existing.id,
                    AccountBalanceSnapshot.as_of_date == today,
                )
                .first()
            )
            if snap is None:
                snap = AccountBalanceSnapshot(
                    account_id=existing.id,
                    as_of_date=today,
                    source="accounts_get",
                )
                db.add(snap)
            snap.current_balance = a.get("current_balance")
            snap.available_balance = a.get("available_balance")
            snap.iso_currency_code = a.get("iso_currency_code")
            snap.limit_amount = a.get("limit")
            snap.pulled_at = utcnow()
            observed.add(existing.id)
        return observed

    def _apply_changes(self, db: Session, item_id: int, payload: dict) -> tuple[int, int, int]:
        added_count = 0
        modified_count = 0
        removed_count = 0
        occurrence_counts: dict[str, int] = {}

        for records in (payload.get("added", []), payload.get("modified", [])):
            for t in records:
                account = self._ensure_account(db, item_id, t["account_id"])
                existing = db.query(Transaction).filter(
                    Transaction.plaid_transaction_id == t["transaction_id"]
                ).first()
                if not is_spending_account(account):
                    if not account.type or account.type.strip().lower() not in {"investment", "brokerage"}:
                        raise ValueError("transaction account classification unavailable")
                    # Keep legacy source rows intact but outside spending queries.
                    continue
                source = t.get("_source") or t
                pending_id = source.get("pending_transaction_id")
                if existing is None and pending_id and not t.get("pending", False):
                    existing = db.query(Transaction).filter(
                        Transaction.plaid_transaction_id == pending_id,
                        Transaction.item_id == item_id,
                        Transaction.account_id == account.id,
                        Transaction.pending.is_(True),
                    ).first()
                if existing is not None and existing.item_id != item_id:
                    raise ValueError("transaction belongs to a different linked item")

                tx_date = t.get("date")
                if isinstance(tx_date, str):
                    tx_date = date.fromisoformat(tx_date)
                amount = Decimal(str(t["amount"]))
                if not amount.is_finite() or amount != amount.quantize(Decimal("0.01")):
                    raise ValueError("Invalid source precision")
                txn_hash = compute_txn_hash(account.mask, tx_date, amount, t["name"])
                values = {
                    "plaid_transaction_id": t["transaction_id"],
                    "account_id": account.id,
                    "item_id": item_id,
                    "date": tx_date,
                    "amount": amount,
                    "name": t["name"],
                    "merchant_name": t.get("merchant_name"),
                    "plaid_category_primary": t.get("plaid_category_primary"),
                    "pending": t.get("pending", False),
                    "raw_json": self._serialize_raw(t),
                }

                if existing is None:
                    if txn_hash not in occurrence_counts:
                        occurrence_counts[txn_hash] = db.query(Transaction).filter(
                            Transaction.txn_hash == txn_hash
                        ).count()
                    txn_occurrence = occurrence_counts[txn_hash]
                    occurrence_counts[txn_hash] += 1
                    new_txn = Transaction(**values, txn_hash=txn_hash, txn_occurrence=txn_occurrence)
                    db.add(new_txn)
                    db.flush()
                    self._reapply_fingerprint(db, new_txn, txn_hash, txn_occurrence)
                    added_count += 1
                    continue

                # A repeated provider record is a no-op.  Content-based hashes
                # are only for restoring annotations after relinking; they must
                # never collapse two legitimate purchases.
                changed = any(getattr(existing, key) != value for key, value in values.items())
                if not changed:
                    continue

                old_account = db.get(Account, existing.account_id)
                old_currency = transaction_currency(existing, old_account) if old_account else None
                new_currency = payload_currency(values["raw_json"], account)
                incoming = Transaction(raw_json=values["raw_json"])
                if _provider_detail(existing) != _provider_detail(incoming) or existing.name != values["name"]:
                    db.query(TransactionAnnotation).filter_by(transaction_id=existing.id).update(
                        {TransactionAnnotation.payment_kind: None})
                if (
                    _plaid_refund_code(existing) != _plaid_refund_code(incoming)
                    or existing.amount != values["amount"]
                    or existing.date != tx_date
                    or existing.account_id != account.id
                    or existing.pending != values["pending"]
                    or old_currency != new_currency
                ):
                    self._clear_reconciliation(db, existing.id)

                old_hash = existing.txn_hash
                for key, value in values.items():
                    setattr(existing, key, value)
                if old_hash != txn_hash:
                    highest = db.query(Transaction.txn_occurrence).filter(
                        Transaction.txn_hash == txn_hash,
                        Transaction.id != existing.id,
                    ).order_by(Transaction.txn_occurrence.desc()).first()
                    existing.txn_hash = txn_hash
                    existing.txn_occurrence = 0 if highest is None else (highest[0] or 0) + 1
                db.flush()
                self._update_applied_fingerprint(db, existing)
                modified_count += 1

        for t in payload.get("removed", []):
            existing = db.query(Transaction).filter(
                Transaction.plaid_transaction_id == t["transaction_id"], Transaction.item_id == item_id
            ).first()
            if existing:
                removed_count += 1
                mark_invalidated(db, existing.id, "source transaction removed")
                self._delete_dependent_rows(db, existing.id)
                db.delete(existing)

        return added_count, modified_count, removed_count

    def _clear_reconciliation(self, db: Session, txn_id: int) -> None:
        """Source changes invalidate derived matches without discarding user notes."""
        mark_invalidated(db, txn_id, "provider changed source transaction")
        db.query(TransactionAnnotation).filter_by(transaction_id=txn_id).update(
            {TransactionAnnotation.payment_kind: None})
        db.query(TransferPair).filter(
            or_(TransferPair.txn_out_id == txn_id, TransferPair.txn_in_id == txn_id)
        ).delete(synchronize_session=False)
        # A rejection records the evidence available at that time. A material
        # provider correction makes that evidence stale, so let the changed
        # record be considered again; unchanged IDs stay durably rejected.
        db.query(RejectedTransferPair).filter(
            or_(RejectedTransferPair.txn_out_id == txn_id, RejectedTransferPair.txn_in_id == txn_id)
        ).delete(synchronize_session=False)
        db.query(TransactionAnnotation).filter(
            TransactionAnnotation.refund_match_transaction_id == txn_id
        ).update(
            {
                TransactionAnnotation.refund_match_transaction_id: None,
                TransactionAnnotation.refund_reason: None,
            },
            synchronize_session=False,
        )

    def _clear_account_transfer_reconciliation(self, db: Session, account_id: int) -> None:
        """Currency is transfer evidence too; a source currency change invalidates it."""
        txn_ids = [
            txn_id for (txn_id,) in db.query(Transaction.id).filter(Transaction.account_id == account_id)
        ]
        if not txn_ids:
            return
        db.query(TransactionAnnotation).filter(TransactionAnnotation.transaction_id.in_(txn_ids)).update(
            {TransactionAnnotation.payment_kind: None})
        for txn_id in txn_ids:
            mark_invalidated(db, txn_id, "provider changed source currency")
        db.query(TransferPair).filter(
            or_(TransferPair.txn_out_id.in_(txn_ids), TransferPair.txn_in_id.in_(txn_ids))
        ).delete(synchronize_session=False)
        db.query(RejectedTransferPair).filter(
            or_(RejectedTransferPair.txn_out_id.in_(txn_ids), RejectedTransferPair.txn_in_id.in_(txn_ids))
        ).delete(synchronize_session=False)

    def _update_applied_fingerprint(self, db: Session, txn: Transaction) -> None:
        """Keep a saved manual correction attached through a provider update."""
        fingerprint = db.query(AnnotationFingerprint).filter(
            AnnotationFingerprint.applied_transaction_id == txn.id
        ).first()
        if not fingerprint:
            return
        fingerprint.txn_hash = txn.txn_hash
        fingerprint.txn_occurrence = txn.txn_occurrence
        fingerprint.txn_date = txn.date
        fingerprint.amount = txn.amount
        fingerprint.name = txn.name
        account = db.get(Account, txn.account_id)
        fingerprint.account_mask = account.mask if account else None

    def _delete_dependent_rows(self, db: Session, txn_id: int) -> None:
        """Drop rows that point at a transaction about to be deleted.

        Nothing cascades (no ORM relationships, and SQLite FKs are off), so
        without this the annotation outlives its transaction and keeps being
        counted by anything that queries annotations directly. The manual part
        of the annotation is not lost — it lives on in annotation_fingerprints
        and is reapplied if the transaction comes back.
        """
        mark_invalidated(db, txn_id, "source transaction removed")
        db.query(TransactionAnnotation).filter(
            TransactionAnnotation.refund_match_transaction_id == txn_id
        ).update(
            {
                TransactionAnnotation.refund_status: None,
                TransactionAnnotation.refund_match_transaction_id: None,
                TransactionAnnotation.refund_reason: None,
            },
            synchronize_session=False,
        )
        db.query(AnnotationFingerprint).filter(
            AnnotationFingerprint.applied_transaction_id == txn_id
        ).update(
            {AnnotationFingerprint.applied_transaction_id: None},
            synchronize_session=False,
        )
        db.query(TransferPair).filter(
            or_(TransferPair.txn_out_id == txn_id, TransferPair.txn_in_id == txn_id)
        ).delete(synchronize_session=False)
        db.query(RejectedTransferPair).filter(
            or_(RejectedTransferPair.txn_out_id == txn_id, RejectedTransferPair.txn_in_id == txn_id)
        ).delete(synchronize_session=False)
        db.query(AnnotationFingerprint).filter(
            AnnotationFingerprint.applied_transaction_id == txn_id
        ).update(
            {AnnotationFingerprint.applied_transaction_id: None, AnnotationFingerprint.applied_at: None},
            synchronize_session=False,
        )
        db.query(CategoryDecisionEvent).filter(
            CategoryDecisionEvent.transaction_id == txn_id
        ).delete(synchronize_session=False)
        db.query(TransactionAnnotation).filter(
            TransactionAnnotation.transaction_id == txn_id
        ).delete(synchronize_session=False)

    def _reapply_fingerprint(self, db: Session, txn: Transaction, txn_hash: str, txn_occurrence: int) -> None:
        candidates = (
            db.query(AnnotationFingerprint)
            .filter(
                AnnotationFingerprint.txn_hash == txn_hash,
                AnnotationFingerprint.txn_occurrence == txn_occurrence,
            )
            .all()
        )
        fingerprint = None
        for candidate in candidates:
            if candidate.applied_transaction_id is None:
                fingerprint = candidate
                break
            still_exists = (
                db.query(Transaction.id)
                .filter(
                    Transaction.id == candidate.applied_transaction_id,
                    Transaction.id != txn.id,
                )
                .first()
            )
            if not still_exists:
                fingerprint = candidate
                break
        if not fingerprint:
            return

        annotation = TransactionAnnotation(
            transaction_id=txn.id,
            user_category=fingerprint.user_category,
            merchant_name_override=fingerprint.merchant_name_override,
            notes=fingerprint.notes,
            reviewed=fingerprint.reviewed,
            is_transfer_override=fingerprint.is_transfer_override,
            refund_status=fingerprint.refund_status,
        )
        db.add(annotation)

        fingerprint.applied_transaction_id = txn.id
        fingerprint.applied_at = utcnow()
        logger.info(
            "Reapplied annotation fingerprint %d to transaction %d (hash=%s occurrence=%d)",
            fingerprint.id, txn.id, txn_hash, txn_occurrence,
        )

    def _ensure_account(self, db: Session, item_id: int, plaid_account_id: str) -> Account:
        account = db.query(Account).filter(Account.plaid_account_id == plaid_account_id).first()
        if not account:
            account = Account(plaid_account_id=plaid_account_id, item_id=item_id, name="Account")
            db.add(account)
            db.flush()
        elif account.item_id != item_id:
            raise ValueError("account belongs to a different linked item")
        return account

    @staticmethod
    def _serialize_raw(t: dict) -> str:
        source = t.get("_source")
        if source is not None:
            return json.dumps(source, default=str)
        return json.dumps({k: v for k, v in t.items() if k != "_source"}, default=str)
