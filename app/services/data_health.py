"""Read-only household checks over posted ledger evidence."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, text

from app.core.time import utcnow
from app.models.models import (Account, AccountBalanceSnapshot, DuplicateCorrection,
                               Item, SyncRun, SyncState, Transaction, TransferPair)
from app.services.balance_reconciliation import balance_checks, sync_is_current
from app.services.transfer_detector import delayed_matches


def check_membership(db):
    """Validate both sides independently of the matching score."""
    rows = db.execute(text("""
        SELECT p.id FROM transfer_pairs p
        LEFT JOIN effective_transactions o ON o.id = p.txn_out_id
        LEFT JOIN effective_transactions i ON i.id = p.txn_in_id
        WHERE p.confirmed = 1 AND (
            o.id IS NULL OR i.id IS NULL OR o.pending OR i.pending
            OR o.account_id = i.account_id OR o.amount <= 0 OR i.amount >= 0
            OR round(o.amount * 100) != -round(i.amount * 100)
            OR o.currency IS NULL OR i.currency IS NULL OR o.currency != i.currency
            OR o.currency IN ('CONFLICT','UNOFFICIAL')
            OR o.is_refund OR i.is_refund OR o.payment_kind IS NOT NULL OR i.payment_kind IS NOT NULL
            OR o.expense_amount != 0 OR i.income_amount != 0
            OR EXISTS (SELECT 1 FROM duplicate_corrections d WHERE d.status='active'
                AND d.duplicate_transaction_id IN (o.id,i.id)))
    """)).scalars()
    return set(rows)


class _Report:
    def __init__(self):
        self.checks = []
        self.issues = []
        self.decisions = []

    def add(self, group, title, ids=(), severity="review", **extra):
        self.issues.append(dict(group=group, title=title, ids=list(ids), severity=severity, **extra))

    def finish(self, group, checked, available=True, success="pass"):
        found = [i for i in self.issues if i["group"] == group]
        status = ("error" if any(i["severity"] == "error" for i in found) else
                  "review" if found else success if checked and available else "unknown")
        self.checks.append(dict(group=group, status=status, checked=checked, count=len(found)))


def health(db):
    revision = db.scalar(text("SELECT version FROM ledger_revision WHERE id=1"))
    now = utcnow()
    cutoff = now - timedelta(hours=48)
    report = _Report()
    items, states, fresh = _check_connections(db, report, cutoff)
    balances = _check_accounts(db, report, items, states, cutoff, fresh)
    paired = _check_transfers(db, report, fresh)
    suppressed = _check_duplicates(db, report)
    evidence = _check_postings(db, report, paired, suppressed, fresh)

    report.issues.sort(key=lambda issue: issue["severity"] != "error")
    for issue in report.issues + report.decisions:
        ids = issue["ids"] + ([issue["match"]] if "match" in issue else [])
        issue["records"] = [dict(id=k, **evidence.get(k, {})) for k in ids]
    return dict(balance_checks=balances, revision=revision, checked_at=now.isoformat() + "Z",
                checks=report.checks, issues=report.issues, decisions=report.decisions)


def _check_connections(db, report, cutoff):
    items = db.query(Item).filter(Item.status == "active").all()
    incomplete = db.query(Item).filter(Item.status.in_(["unlink_pending", "remote_removed"])).all()
    for item in incomplete:
        reason = "Remote removal unverified" if item.status == "unlink_pending" else "Local cleanup incomplete"
        report.add("Connection removal", f"{item.institution_name or 'Connection'} · {reason}", retry=item.id)
    report.finish("Connection removal", len(incomplete) + len(items))
    states = {s.item_id: s for s in db.query(SyncState)}
    latest = db.query(func.max(SyncRun.id)).filter_by(is_historical=True).group_by(SyncRun.item_id)
    history = {run.item_id: run for run in db.query(SyncRun).filter(SyncRun.id.in_(latest))}
    historical = 0
    for item in items:
        run = history.get(item.id)
        if run:
            historical += 1
            if run.status != "success":
                report.add("Historical imports", f"{item.institution_name or 'Connection'} · {run.status}", link="/accounts")
        state = states.get(item.id)
        last = state and state.last_success_at
        if not sync_is_current(state, cutoff):
            reason = "Last success " + str(last) + " UTC" if last else "No successful sync recorded"
            if state and (state.last_error_code or state.consecutive_failures):
                reason = "Sync failed. " + reason
            report.add("Sync within 48 hours", f"{item.institution_name or 'Connection'} · {reason}", link="/accounts")
    fresh = bool(items) and not report.issues
    report.finish("Historical imports", historical, historical == len(items))
    report.finish("Sync within 48 hours", len(items))
    return items, states, fresh


def _check_accounts(db, report, items, states, cutoff, fresh):
    pulls = dict(db.query(AccountBalanceSnapshot.account_id, func.max(AccountBalanceSnapshot.pulled_at))
                 .filter(AccountBalanceSnapshot.current_balance.isnot(None))
                 .group_by(AccountBalanceSnapshot.account_id).all())
    accounts = db.query(Account).filter(Account.item_id.in_([i.id for i in items])).all()
    for a in accounts:
        if a.current_balance is None or a.id not in pulls or pulls[a.id] < cutoff:
            report.add("Recent balance snapshots", f"{a.nickname or a.name} · missing or stale balance", link="/accounts")
    report.finish("Recent balance snapshots", len(accounts), fresh)
    # A repeated institution + mask is a hint only. Never merge accounts.
    groups = defaultdict(list)
    institutions = {i.id: i.institution_id for i in items}
    for a in accounts:
        if a.mask and institutions.get(a.item_id):
            groups[institutions[a.item_id], a.type, a.mask].append(a)
    for (_, _, mask), group in groups.items():
        if len({a.item_id for a in group}) > 1:
            report.add("Linked account overlap", f"Multiple connections include an account ending {mask}. Check for duplicate history.",
                link="/accounts")
    covered = sum(map(len, groups.values()))
    report.finish("Linked account overlap", covered, fresh and covered == len(accounts))
    balances = list(balance_checks(db, accounts, cutoff, states))
    group = "Balance changes"
    for r in balances:
        if r["status"] == "review":
            report.add(group, f"{r['account']} · balance changed by ${r['balance_change']:,.2f}, "
                f"posted activity by ${r['posted_change']:,.2f}. Difference ${r['difference']:,.2f}. "
                "Plaid may refresh balances and postings at different times. Check again after sync.",
                link="/accounts")
    checked = sum(r["status"] != "unknown" for r in balances)
    report.finish(group, checked, checked == len(balances), success="consistent")
    report.finish("Complete history · unverified", 0)
    return balances


def _check_transfers(db, report, fresh):
    pairs = db.query(TransferPair).order_by(TransferPair.id).all()
    invalid = check_membership(db)
    paired = set()
    for p in pairs:
        ids = [p.txn_out_id, p.txn_in_id]
        paired.update(ids)
        if p.id in invalid:
            report.add("Transfer integrity", "Invalid transfer membership or contribution", ids, "error", link="/transfers")
        elif not p.confirmed:
            report.add("Transfer suggestions", "Possible internal transfer", ids, pair=p.id)
    report.finish("Transfer integrity", sum(p.confirmed for p in pairs))
    report.finish("Transfer suggestions", len(pairs), fresh)
    return paired


def _check_duplicates(db, report):
    suppressed = set()
    corrections = db.query(DuplicateCorrection).filter_by(status="active").all()
    for c in corrections:
        suppressed.add(c.duplicate_transaction_id)
        ids = [c.canonical_transaction_id, c.duplicate_transaction_id]
        a, b = [db.get(Transaction, k) if k else None for k in ids]
        if not a or not b or a.account_id != b.account_id or a.amount != b.amount or a.id == b.id:
            report.add("Duplicate corrections", "Inconsistent correction", [k for k in ids if k], "error", link="/transactions")
    report.finish("Duplicate corrections", len(corrections))
    return suppressed


def _check_postings(db, report, paired, suppressed, fresh):
    held = defaultdict(list)
    evidence = {}
    count = 0
    for row in db.execute(text("""
        SELECT id, date, amount, account_name, account_nickname, name, currency, is_transfer,
               payment_signal, payment_hint, payment_kind, refund_status, expense_amount, income_amount
        FROM effective_transactions WHERE pending=0 ORDER BY date, id
    """)).mappings():
        k = row["id"]
        amount = Decimal(str(row["amount"]))
        weak = row["payment_hint"] and not row["is_transfer"] and k not in suppressed
        if weak or row["payment_signal"] or row["payment_kind"] or k in paired or row["refund_status"] == "likely":
            evidence[k] = dict(date=row["date"], account=row["account_nickname"] or row["account_name"],
                               name=row["name"], amount=amount, currency=row["currency"],
                               spend=row["expense_amount"], income=row["income_amount"])
        if k in suppressed:
            if row["expense_amount"] or row["income_amount"]:
                report.add("Posted contributions", "Suppressed duplicate contributes to totals", [k], "error")
            continue
        count += 1
        if row["currency"] != "USD":
            report.add("Reporting currency", "Unsupported or unknown currency", [k])
        if row["is_transfer"]:
            continue
        if row["payment_signal"] or row["payment_kind"] == "own":
            if row["expense_amount"] or row["income_amount"]:
                report.add("Posted contributions", "Held payment contributes to totals", [k], "error")
        elif Decimal(str(row["expense_amount"])) - Decimal(str(row["income_amount"])) != amount:
            report.add("Posted contributions", "Posting does not reconcile to recorded amount", [k], "error")
        if row["refund_status"] == "likely":
            report.add("Likely refunds", "Likely refund · reduces spending", [k])
        if weak:
            report.add("Card payments", "Possible card payment · currently counted", [k], payment=k)
        if row["payment_signal"]:
            held[amount].append(k)
        if row["payment_kind"]:
            report.decisions.append(dict(title="Payment classified as " + row["payment_kind"], ids=[k], undo=k))
    held_ids = [k for ids in held.values() for k in ids]
    matches = delayed_matches(db, set(held_ids) - paired)
    for k in held_ids:
        extra = {"match": matches[k]} if k in matches else {}
        report.add("Card payments", "Unresolved card payment · excluded from spending and income", [k], payment=k, **extra)
    for group in ("Posted contributions", "Reporting currency", "Likely refunds", "Card payments"):
        report.finish(group, count, fresh or group == "Posted contributions")
    return evidence
