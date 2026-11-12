"""Shared SQL expressions for realized cashflow reporting.

Plaid amounts use the ledger sign convention: purchases are positive and money
entering an account is negative. An unconfirmed transfer is only a review
candidate, so it remains in realized totals until confirmed.
"""
import calendar
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import case, exists, func, select

from app.services.account_domain import spending_activity
from app.models.models import Account, DuplicateCorrection, Transaction, TransactionAnnotation, TransferPair


def comparison_bounds(reporting_date: date, granularity: str = "monthly", window: str = "calendar"):
    """Inclusive calendar MTD/YTD or adjacent equal 30/365-day rolling bounds."""
    if window == "rolling":
        days = 365 if granularity == "yearly" else 30
        start = reporting_date - timedelta(days=days - 1)
        return start, reporting_date, start - timedelta(days=days), start - timedelta(days=1)
    if granularity == "yearly":
        previous_year = reporting_date.year - 1
        previous_end = date(previous_year, reporting_date.month, min(
            reporting_date.day, calendar.monthrange(previous_year, reporting_date.month)[1]))
        return date(reporting_date.year, 1, 1), reporting_date, date(previous_year, 1, 1), previous_end
    start = reporting_date.replace(day=1)
    prior_last = start - timedelta(days=1)
    complete_month = reporting_date.day == calendar.monthrange(reporting_date.year, reporting_date.month)[1]
    prior_end = prior_last if complete_month else prior_last.replace(day=min(reporting_date.day, prior_last.day))
    return start, reporting_date, prior_last.replace(day=1), prior_end


def currency_expression(transaction=Transaction, account=Account):
    """Provider currency wins; account currency is explicit fallback evidence.

    An unofficial currency must not fall back to the account's ISO currency.
    Malformed provider JSON cannot supply trustworthy currency evidence.
    """
    raw = case((func.json_valid(transaction.raw_json), transaction.raw_json), else_="{}")
    provider = func.nullif(func.upper(func.trim(func.json_extract(raw, "$.iso_currency_code"))), "")
    unofficial = func.nullif(func.trim(func.json_extract(raw, "$.unofficial_currency_code")), "")
    account_currency = func.nullif(func.upper(func.trim(account.currency)), "")
    return case(
        (transaction.raw_json.is_not(None) & ~func.json_valid(transaction.raw_json), None),
        (unofficial.is_not(None), "UNOFFICIAL"),
        (provider.is_not(None) & account_currency.is_not(None) & (provider != account_currency), "CONFLICT"),
        else_=func.coalesce(provider, account_currency),
    )


def currency_reporting(currencies):
    """Refuse unsupported nominal sums without changing successful API shapes."""
    values = set(currencies)
    known = sorted(value for value in values if value is not None)
    status = "empty" if not values else "unknown" if None in values else "mixed" if len(values) > 1 else "single"
    metadata = {
        "currency": known[0] if status == "single" else None,
        "currency_status": status,
        "currencies": known,
        "history_coverage": "unverified",
        "duplicate_account_coverage": "unverified",
        "qualification": "Recorded activity only. Historical and duplicate-account coverage are unverified; missing records are not verified zero spending.",
    }
    if values and values != {"USD"}:
        raise HTTPException(status_code=422, detail={
            "code": "unsupported_currency_scope",
            "message": "This aggregate requires known USD currency throughout its scope. Mixed, unknown, and non-USD aggregates are unsupported; no conversion is performed.",
            **metadata,
        })
    return metadata


def reporting_scope(db, start=None, end=None, *, include_transfers=False, expense_only=False, account_ids=None):
    """Qualify the same posted scope as the aggregate without exporting its rows."""
    q = db.query(currency_expression(), func.count(Transaction.id), func.min(Transaction.date), func.max(Transaction.date)).join(
        Account, Account.id == Transaction.account_id)
    q = posted_activity(q, include_transfers=include_transfers)
    if account_ids:
        q = q.filter(Transaction.account_id.in_(account_ids))
    if start is not None:
        q = q.filter(Transaction.date >= start)
    if end is not None:
        q = q.filter(Transaction.date <= end)
    if expense_only:
        q = q.filter(Transaction.amount > 0)
    rows = q.group_by(currency_expression()).all()
    metadata = currency_reporting(row[0] for row in rows)
    held = q.with_entities(func.count(Transaction.id),
                           func.sum(case((Transaction.amount > 0, Transaction.amount), else_=0)),
                           func.sum(case((Transaction.amount < 0, -Transaction.amount), else_=0))
                           ).outerjoin(TransactionAnnotation, TransactionAnnotation.transaction_id == Transaction.id)
    count, outgoing, incoming = exclude_confirmed_transfers(held).filter(unresolved()).one()
    metadata.update({
        "unresolved_count": count,
        "unresolved_outgoing": float(outgoing or 0),
        "unresolved_incoming": float(incoming or 0),
        "start_date": str(start) if start else None,
        "end_date": str(end) if end else None,
        "recorded_row_count": sum(row[1] for row in rows),
        "first_recorded_date": str(min(row[2] for row in rows)) if rows else None,
        "last_recorded_date": str(max(row[3] for row in rows)) if rows else None,
    })
    return metadata


def comparison_reporting(db, bounds, *, account_ids=None):
    start, end, prior_start, prior_end = bounds
    current = reporting_scope(db, start, end, account_ids=account_ids)
    previous = reporting_scope(db, prior_start, prior_end, account_ids=account_ids)
    current_days = (end - start).days + 1
    prior_days = (prior_end - prior_start).days + 1
    duration_warning = (
        f" Unequal period lengths: current {current_days} days versus previous "
        f"{prior_days} days. Raw totals are not normalized for duration."
        if current_days != prior_days else ""
    )
    warnings = []
    for label, scope in [("Selected", current), ("Previous", previous)]:
        if scope["unresolved_count"]:
            warnings.append(f"{label} period provisional. Excluded card payments awaiting review "
                            f"({scope['unresolved_count']}) · ${scope['unresolved_outgoing']:,.2f} outgoing "
                            f"and ${scope['unresolved_incoming']:,.2f} incoming.")
    return {
        **current,
        "reporting_date": str(end),
        "current_period": current,
        "previous_period": previous,
        "comparison_available": not warnings and bool(current["recorded_row_count"] and previous["recorded_row_count"]),
        "comparison_qualification": (
            " ".join(warnings) + " Comparison of recorded activity only; historical coverage is unverified."
            + duration_warning
        ),
    }


def exclude_confirmed_transfers(query):
    return query.filter(
        ~Transaction.id.in_(select(TransferPair.txn_out_id).where(TransferPair.confirmed.is_(True))),
        ~Transaction.id.in_(select(TransferPair.txn_in_id).where(TransferPair.confirmed.is_(True))),
    )


def exclude_active_duplicates(query):
    """Exclude only the explicitly marked duplicate from financial queries."""
    return query.filter(~exists(select(1).where(
        DuplicateCorrection.status == "active",
        DuplicateCorrection.duplicate_transaction_id == Transaction.id,
    )))


def posted_activity(query, *, include_transfers: bool = False):
    query = spending_activity(query)
    query = query.filter(Transaction.pending.is_(False))
    query = query if include_transfers else exclude_confirmed_transfers(query)
    return exclude_active_duplicates(query)


def is_refund():
    return (Transaction.amount < 0) & TransactionAnnotation.refund_status.in_(["confirmed", "likely"])


def card_signal(t=Transaction):
    raw = case((func.json_valid(t.raw_json), t.raw_json), else_="{}")
    detail = func.upper(func.json_extract(raw, "$.personal_finance_category.detailed"))
    def accounts(kind):
        return t.account_id.in_(select(Account.id).where(Account.type == kind).correlate(None))
    direction = ((t.amount > 0) & accounts("depository")) | ((t.amount < 0) & accounts("credit"))
    return direction & func.coalesce(detail.in_(["LOAN_PAYMENTS_CREDIT_CARD_PAYMENT",
                                                 "CREDIT_CARD_PAYMENT"]), False)


def weak_payment(t=Transaction, a=TransactionAnnotation):
    """Hints can open a review but cannot silently exclude an expense."""
    description = func.upper(func.coalesce(t.name, ""))
    label = func.upper(func.coalesce(a.user_category, a.rule_category, ""))
    hints = ((label == "FINANCE/CREDIT_CARD_PAYMENT") | description.contains("CREDIT CARD PAYMENT")
             | description.contains("CARD AUTOPAY") | description.contains("CREDIT CRD AUTOPAY"))
    return (hints & ~card_signal(t) & a.payment_kind.is_(None)
            & ~func.coalesce(a.refund_status.in_(["confirmed", "likely"]), False))


def unresolved(t=Transaction, a=TransactionAnnotation):
    return (a.payment_kind.is_(None) & card_signal(t)
            & ~func.coalesce((t.amount < 0) & a.refund_status.in_(["confirmed", "likely"]), False))


def held_payment():
    return unresolved() | (func.coalesce(TransactionAnnotation.payment_kind, "") == "own")


def expense_amount():
    """Positive charges less confirmed/likely refunds, in the refund's posting period."""
    return case((held_payment(), 0), (is_refund(), Transaction.amount), (Transaction.amount > 0, Transaction.amount), else_=0)


def income_amount():
    return case(
        (held_payment(), 0),
        ((Transaction.amount < 0) & ~func.coalesce(is_refund(), False), -Transaction.amount),
        else_=0,
    )
