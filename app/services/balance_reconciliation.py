"""Compare observed changes across completed Plaid syncs, without inferring a bank cutoff."""
from collections import defaultdict
from decimal import Decimal

from app.core.time import utcnow
from app.models.models import Account, BalanceCheckpoint, Transaction
from app.services.accounting import currency_expression, posted_activity


def posted_totals(db, accounts):
    # Include both sides of transfers, refunds and unresolved payments. Only
    # pending records and the suppressed leg of a duplicate are excluded.
    totals = defaultdict(Decimal)
    invalid = set()
    query = db.query(Transaction.account_id, Transaction.amount, currency_expression()).join(
        Account, Account.id == Transaction.account_id
    ).filter(Transaction.account_id.in_([a.id for a in accounts]))
    for key, amount, currency in posted_activity(query, include_transfers=True):
        if currency != "USD":
            invalid.add(key)
        totals[key] += amount
    return totals, invalid


def sync_is_current(state, cutoff):
    return bool(state and state.last_success_at and state.last_success_at >= cutoff
                and not state.last_error_code and not state.consecutive_failures)


def observe(db, item_id, observed_ids, history_complete):
    """Capture a baseline only after a whole incremental batch in its savepoint."""
    accounts = db.query(Account).filter_by(item_id=item_id).all()
    if not history_complete:
        db.query(BalanceCheckpoint).filter(
            BalanceCheckpoint.account_id.in_([a.id for a in accounts])
        ).delete(synchronize_session="fetch")
        return
    totals, invalid = posted_totals(db, accounts)
    now = utcnow()
    for account in accounts:
        anchor = db.get(BalanceCheckpoint, account.id)
        if (account.id not in observed_ids or account.id in invalid
                or account.type not in ("credit", "depository") or account.currency != "USD"
                or account.current_balance is None):
            if anchor:
                db.delete(anchor)
            continue
        if not anchor:
            anchor = BalanceCheckpoint(account_id=account.id)
            db.add(anchor)
        if anchor.account_type != account.type or anchor.currency != account.currency:
            anchor.account_type = account.type
            anchor.currency = account.currency
            anchor.opening_at = now
            anchor.opening_balance = account.current_balance
            anchor.opening_posted = totals[account.id]
        # Keep the initial reference even after a disagreement. A no-op sync
        # must not silently erase a difference, including on the same day.
        anchor.latest_at = now
    db.flush()


def balance_checks(db, accounts, cutoff, states):
    totals, invalid = posted_totals(db, accounts)
    checkpoints = {ref.account_id: ref for ref in db.query(BalanceCheckpoint)}
    for account in accounts:
        ref = checkpoints.get(account.id)
        name = account.nickname or account.name
        if account.mask:
            name += f" ··{account.mask}"
        result = dict(account=name, account_id=account.id, status="unknown")
        if account.type not in ("depository", "credit"):
            reason = "Only deposit and credit accounts are supported"
        elif account.currency != "USD" or account.id in invalid:
            reason = "Missing or unsupported currency"
        elif account.current_balance is None:
            reason = "Current balance unavailable"
        elif not sync_is_current(states.get(account.item_id), cutoff):
            reason = "Sync failed or stale"
        elif not ref or ref.currency != account.currency or ref.account_type != account.type:
            reason = "Waiting for a completed history sync and current balance"
        elif ref.latest_at == ref.opening_at or ref.latest_at < cutoff:
            reason = "Waiting for a second successful sync"
        else:
            # Plaid outflows lower deposit assets and increase a card's debt.
            change = totals[account.id] - ref.opening_posted
            if account.type == "depository":
                change = -change
            observed = Decimal(str(account.current_balance)) - ref.opening_balance
            delta = observed - change
            result.update(status="review" if delta else "consistent",
                          balance_change=observed, posted_change=change, difference=delta,
                          start=ref.opening_at.isoformat() + "Z", end=ref.latest_at.isoformat() + "Z")
            reason = "Different changes" if delta else "Changes agree"
        yield dict(result, reason=reason)
