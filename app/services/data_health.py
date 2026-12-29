"""Read-only household checks over posted ledger evidence."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, text

from app.core.time import utcnow
from app.models.models import (Account, AccountBalanceSnapshot, DuplicateCorrection,
                               Item, SyncRun, SyncState, Transaction, TransferPair)
from app.services.balance_reconciliation import balance_checks
from app.services.transfer_detector import MAX_POSTING_GAP_DAYS, _rejected_pairs, validate_pair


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


def health(db):
    revision = db.scalar(text("SELECT version FROM ledger_revision WHERE id=1"))
    now = utcnow()
    cutoff = now - timedelta(hours=48)
    checks, issues, decisions = [], [], []

    def add(group, title, ids=(), severity="review", **extra):
        issues.append(dict(group=group, title=title, ids=list(ids), severity=severity, **extra))

    def finish(group, checked, available=True):
        found = [i for i in issues if i["group"] == group]
        status = ("error" if any(i["severity"] == "error" for i in found) else
                  "review" if found else "pass" if checked and available else "unknown")
        checks.append(dict(group=group, status=status, checked=checked, count=len(found)))

    items = db.query(Item).filter(Item.status == "active").all()
    incomplete = db.query(Item).filter(Item.status.in_(["unlink_pending", "remote_removed"])).all()
    for item in incomplete:
        reason = "Remote removal unverified" if item.status == "unlink_pending" else "Local cleanup incomplete"
        add("Connection removal", f"{item.institution_name or 'Connection'} · {reason}", retry=item.id)
    finish("Connection removal", len(incomplete) + len(items))
    historical = 0
    for item in items:
        run = db.query(SyncRun).filter_by(item_id=item.id, is_historical=True).order_by(SyncRun.id.desc()).first()
        if run:
            historical += 1
            if run.status != "success":
                add("Historical imports", f"{item.institution_name or 'Connection'} · {run.status}", link="/accounts")
        state = db.get(SyncState, item.id)
        last = state and state.last_success_at
        if not last or last < cutoff or state.last_error_code or state.consecutive_failures:
            reason = "Last success " + str(last) + " UTC" if last else "No successful sync recorded"
            if state and (state.last_error_code or state.consecutive_failures):
                reason = "Sync failed. " + reason
            add("Sync within 48 hours", f"{item.institution_name or 'Connection'} · {reason}", link="/accounts")
    fresh = bool(items) and not issues
    finish("Historical imports", historical, historical == len(items))
    finish("Sync within 48 hours", len(items))
    pulls = dict(db.query(AccountBalanceSnapshot.account_id, func.max(AccountBalanceSnapshot.pulled_at))
                 .filter(AccountBalanceSnapshot.current_balance.isnot(None))
                 .group_by(AccountBalanceSnapshot.account_id).all())
    accounts = db.query(Account).filter(Account.item_id.in_([i.id for i in items])).all()
    for a in accounts:
        if a.current_balance is None or a.id not in pulls or pulls[a.id] < cutoff:
            add("Recent balance snapshots", f"{a.nickname or a.name} · missing or stale balance", link="/accounts")
    finish("Recent balance snapshots", len(accounts), fresh)
    # A repeated institution + mask is a hint only. Never merge accounts.
    groups = defaultdict(list)
    institutions = {i.id: i.institution_id for i in items}
    for a in accounts:
        if a.mask and institutions.get(a.item_id):
            groups[institutions[a.item_id], a.type, a.mask].append(a)
    for (_, _, mask), group in groups.items():
        if len({a.item_id for a in group}) > 1:
            add("Linked account overlap", f"Multiple connections include an account ending {mask}. Check for duplicate history.",
                link="/accounts")
    finish("Linked account overlap", sum(map(len, groups.values())),
           fresh and sum(map(len, groups.values())) == len(accounts))
    balances = list(balance_checks(db, accounts, cutoff))
    group = "Balance changes"
    for r in balances:
        if r["status"] == "review":
            add(group, f"{r['account']} · balance changed by ${r['balance_change']:,.2f}, "
                f"posted activity by ${r['posted_change']:,.2f}. Difference ${r['difference']:,.2f}. "
                "Plaid may refresh balances and postings at different times. Check again after sync.",
                link="/accounts")
    checked = sum(r["status"] != "unknown" for r in balances)
    finish(group, checked, False)
    if checked and checked == len(balances) and not checks[-1]["count"]:
        checks[-1]["status"] = "consistent"
    finish("Complete history · unverified", 0)

    pairs = db.query(TransferPair).order_by(TransferPair.id).all()
    invalid = check_membership(db)
    paired = set()
    for p in pairs:
        ids = [p.txn_out_id, p.txn_in_id]
        paired.update(ids)
        if p.id in invalid:
            add("Transfer integrity", "Invalid transfer membership or contribution", ids, "error", link="/transfers")
        elif not p.confirmed:
            add("Transfer suggestions", "Possible internal transfer", ids, pair=p.id)
    finish("Transfer integrity", sum(p.confirmed for p in pairs))
    finish("Transfer suggestions", len(pairs), fresh)

    suppressed = set()
    corrections = db.query(DuplicateCorrection).filter_by(status="active").all()
    for c in corrections:
        suppressed.add(c.duplicate_transaction_id)
        ids = [c.canonical_transaction_id, c.duplicate_transaction_id]
        a, b = [db.get(Transaction, k) if k else None for k in ids]
        if not a or not b or a.account_id != b.account_id or a.amount != b.amount or a.id == b.id:
            add("Duplicate corrections", "Inconsistent correction", [k for k in ids if k], "error", link="/transactions")
    finish("Duplicate corrections", len(corrections))

    from app.services.accounting import posted_activity, weak_payment
    from app.models.models import TransactionAnnotation
    weak = {k for k, in posted_activity(db.query(Transaction.id).outerjoin(
        TransactionAnnotation, TransactionAnnotation.transaction_id == Transaction.id
    )).filter(weak_payment())}
    held = defaultdict(list)
    evidence = {}
    count = 0
    for row in db.execute(text("""
        SELECT id, date, amount, account_name, account_nickname, name, currency, is_transfer,
               payment_signal, payment_kind, refund_status, expense_amount, income_amount
        FROM effective_transactions WHERE pending=0 ORDER BY date, id
    """)).mappings():
        k = row["id"]
        amount = Decimal(str(row["amount"]))
        if k in weak or row["payment_signal"] or row["payment_kind"] or k in paired or row["refund_status"] == "likely":
            evidence[k] = dict(date=row["date"], account=row["account_nickname"] or row["account_name"],
                               name=row["name"], amount=amount, currency=row["currency"],
                               spend=row["expense_amount"], income=row["income_amount"])
        if k in suppressed:
            if row["expense_amount"] or row["income_amount"]:
                add("Posted contributions", "Suppressed duplicate contributes to totals", [k], "error")
            continue
        count += 1
        if row["currency"] != "USD":
            add("Reporting currency", "Unsupported or unknown currency", [k])
        if row["is_transfer"]:
            continue
        if row["payment_signal"] or row["payment_kind"] == "own":
            if row["expense_amount"] or row["income_amount"]:
                add("Posted contributions", "Held payment contributes to totals", [k], "error")
        elif Decimal(str(row["expense_amount"])) - Decimal(str(row["income_amount"])) != amount:
            add("Posted contributions", "Posting does not reconcile to recorded amount", [k], "error")
        if row["refund_status"] == "likely":
            add("Likely refunds", "Likely refund · reduces spending", [k])
        if k in weak:
            add("Card payments", "Possible card payment · currently counted", [k], payment=k)
        if row["payment_signal"]:
            held[amount].append(k)
        if row["payment_kind"]:
            decisions.append(dict(title="Payment classified as " + row["payment_kind"], ids=[k], undo=k))
    matches = delayed_matches(db, held, paired, evidence)
    for ids in held.values():
        for k in ids:
            extra = {"match": matches[k]} if k in matches else {}
            add("Card payments", "Unresolved card payment · excluded from spending and income", [k], payment=k, **extra)
    for group in ("Posted contributions", "Reporting currency", "Likely refunds", "Card payments"):
        finish(group, count, fresh or group == "Posted contributions")
    issues.sort(key=lambda i: i["severity"] != "error")
    for issue in issues + decisions:
        issue["records"] = [dict(id=k, **evidence.get(k, {})) for k in issue["ids"] + (
            [issue["match"]] if "match" in issue else [])]
    return dict(balance_checks=balances, revision=revision, checked_at=now.isoformat() + "Z", checks=checks, issues=issues, decisions=decisions)


def delayed_matches(db, held, paired, evidence):
    """Suggest only isolated edges in the graph of eligible manual pairs."""
    rejected = _rejected_pairs(db)
    neighbors = defaultdict(list)
    gap = timedelta(days=MAX_POSTING_GAP_DAYS)

    def posted(k):
        return date.fromisoformat(evidence[k]["date"])

    for amount, debits in held.items():
        if amount <= 0 or -amount not in held:
            continue
        credits = sorted((posted(k), k) for k in held[-amount] if k not in paired)
        dates = [day for day, _ in credits]
        for debit in debits:
            if debit in paired:
                continue
            day = posted(debit)
            lo = bisect_left(dates, day - gap)
            hi = bisect_right(dates, day + gap)
            for _, credit in credits[lo:hi]:
                if (debit, credit) in rejected:
                    continue
                try:
                    validate_pair(db, db.get(Transaction, debit), db.get(Transaction, credit))
                except ValueError:
                    continue
                neighbors[debit].append(credit)
                neighbors[credit].append(debit)
    return {k: ids[0] for k, ids in neighbors.items()
            if len(ids) == 1 and len(neighbors[ids[0]]) == 1 and evidence[k]["amount"] > 0}
