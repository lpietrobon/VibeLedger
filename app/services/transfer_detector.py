"""Pair posted outflows (positive) with inflows (negative) on linked accounts.

Detection requires mutually closest candidates. Delayed manual suggestions
require a single eligible partner on each side. Only confirmation changes totals.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from bisect import bisect_left, bisect_right
from datetime import timedelta
from operator import attrgetter

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

from app.services.account_domain import spending_activity, is_spending_account
from app.models.models import (
    Account,
    Item,
    RejectedTransferPair,
    Transaction,
    TransactionAnnotation,
    TransferPair,
)
from app.services.category_resolver import detailed_category
from app.services.duplicate_corrections import active_duplicate_ids, transaction_currency
from app.services.refund_detector import _plaid_refund_code


MAX_POSTING_GAP_DAYS = 14
# Card issuers can post the credit to the card before the funding account's
# outflow.  Keep this exception deliberately narrower than the manual-pair
# validation window and the generic detector window: PI-06 observed gaps of up
# to four days, while unrelated reverse-order equal amounts remain invalid.
CARD_PAYMENT_REVERSE_GAP_DAYS = 4
CARD_PAYMENT_CATEGORY = "FINANCE/CREDIT_CARD_PAYMENT"
_PAYMENT_WORD = re.compile(r"\bpayment\b|\bautopay\b", re.IGNORECASE)
_SIGNATURE_WORD = re.compile(r"[^a-z0-9]+")
_DATE_TOKEN = re.compile(r"(?<!\d)(?P<date>\d{8}|\d{6})(?!\d)")
# This is intentionally a grammar, not digit stripping.  A manually confirmed
# route can reuse a changing provider reference only when the description is a
# known payment form ending in exactly one four-digit ``REF`` token.  Account
# suffixes, dates, arbitrary prose, and multiple/unbounded numeric tokens do
# not satisfy this rule.
_BOUNDED_ROUTE_REFERENCE = re.compile(
    r"^(?P<prefix>[a-z][a-z ]{3,}) ref (?P<reference>\d{4})$"
)


def _provider_detail(txn: Transaction) -> str:
    """Return the normalized provider detailed category without inferring one."""
    try:
        raw = json.loads(txn.raw_json or "{}")
    except (TypeError, ValueError):
        return ""
    if not isinstance(raw, dict):
        return ""
    category = raw.get("personal_finance_category") or {}
    if not isinstance(category, dict):
        return ""
    detailed = category.get("detailed") or ""
    return detailed.upper() if isinstance(detailed, str) else ""


def _has_structured_transfer_evidence(txn: Transaction) -> bool:
    """Accept explicit provider transfer/payment classifications, never prose alone."""
    detail = _provider_detail(txn)
    return "TRANSFER" in detail or "CREDIT_CARD_PAYMENT" in detail


def _normalized_signature(txn: Transaction) -> str:
    """A deliberately exact, stable name signature for a user-confirmed route."""
    return _SIGNATURE_WORD.sub(" ", (txn.name or "").lower()).strip()


def _bounded_reference_signature(txn: Transaction) -> str | None:
    """Return the stable text around one explicit four-digit route reference.

    This is deliberately more restrictive than normalizing all numbers: only a
    named ``REF`` suffix on an otherwise alphabetic payment description can
    vary.  The returned prefix is evidence of a specific manual route, not a
    fuzzy merchant or account-name match.
    """
    match = _BOUNDED_ROUTE_REFERENCE.fullmatch(_normalized_signature(txn))
    return match.group("prefix").strip() if match else None


def _is_checking(account: Account | None) -> bool:
    return bool(
        account
        and (account.type or "").lower() == "depository"
        and (account.subtype or "").lower().replace("_", " ") == "checking"
    )


def _is_credit_card(account: Account | None) -> bool:
    return bool(
        account
        and (account.type or "").lower() == "credit"
        and (account.subtype or "").lower().replace("_", " ") == "credit card"
    )


def _explicit_category(txn: Transaction, annotation: TransactionAnnotation | None) -> str | None:
    if annotation and annotation.user_category:
        return annotation.user_category
    if annotation and annotation.rule_category:
        return annotation.rule_category
    return None


def _provider_card_payment_detail(txn: Transaction) -> bool:
    """Recognize Plaid's explicit credit-card-payment detail, if present."""
    detail = _provider_detail(txn)
    return "CREDIT_CARD" in detail and "PAYMENT" in detail


def _active_linked_accounts(db: Session, out: Transaction, inn: Transaction) -> bool:
    """Both legs must remain inside the active linked-account boundary."""
    out_account = db.get(Account, out.account_id)
    in_account = db.get(Account, inn.account_id)
    if not out_account or not in_account:
        return False
    out_item = db.get(Item, out_account.item_id)
    in_item = db.get(Item, in_account.item_id)
    return bool(out_item and in_item and out_item.status == "active" and in_item.status == "active")


def _has_payment_evidence(txn: Transaction, annotation: TransactionAnnotation | None) -> bool:
    """Require explicit payment evidence on each leg of the card exception.

    An exact user/rule category or provider detailed category is strongest.  A
    provider description containing payment/autopay is retained as evidence for
    issuers whose category detail is absent, as documented by PI-06.
    """
    category = (_explicit_category(txn, annotation) or "").upper()
    if category == CARD_PAYMENT_CATEGORY:
        return True
    if _provider_card_payment_detail(txn):
        return True
    return bool(_PAYMENT_WORD.search(txn.name or "") or _PAYMENT_WORD.search(txn.merchant_name or ""))


def _is_evidence_qualified_card_repayment(
    db: Session,
    out: Transaction,
    inn: Transaction,
) -> bool:
    """Return true only for a checking outflow ↔ credit-card payment credit."""
    out_account = db.get(Account, out.account_id)
    in_account = db.get(Account, inn.account_id)
    # The exception is specifically for a checking-account repayment whose
    # receipt was posted on the credit-card side first.  A reverse credit-card
    # outflow to checking is a different movement and must retain the generic
    # posting-order guard.
    if not (_is_checking(out_account) and _is_credit_card(in_account)):
        return False

    annotations = {
        row.transaction_id: row
        for row in db.query(TransactionAnnotation).filter(
            TransactionAnnotation.transaction_id.in_([out.id, inn.id])
        ).all()
    }
    return _has_payment_evidence(out, annotations.get(out.id)) and _has_payment_evidence(
        inn, annotations.get(inn.id)
    )


def _one_sided_structured_card_repayment_evidence(
    db: Session, out: Transaction, inn: Transaction
) -> dict[str, str] | None:
    """Recognize a card repayment when the issuer miscategorizes its receipt.

    Some providers label the credit-card receipt as wages even though the
    funding-account leg carries Plaid's explicit credit-card-payment detail.
    That bad destination category must not veto stronger independent evidence,
    but one structured leg alone is not enough.  The account direction must be
    checking -> credit card, the receipt itself must contain payment evidence,
    and a standalone provider date token must equal the card receipt date.
    Exact amount, currency, date bounds, active accounts, and a mutually unique
    counterpart are enforced by validation/candidate matching.
    """
    out_account = db.get(Account, out.account_id)
    in_account = db.get(Account, inn.account_id)
    if not (_is_checking(out_account) and _is_credit_card(in_account)):
        return None
    if not _provider_card_payment_detail(out):
        return None

    annotation = (
        db.query(TransactionAnnotation)
        .filter(TransactionAnnotation.transaction_id == inn.id)
        .one_or_none()
    )
    if not _has_payment_evidence(inn, annotation):
        return None
    expected_dates = {inn.date.strftime("%y%m%d"), inn.date.strftime("%Y%m%d")}
    date_token = next(
        (
            match.group("date")
            for text in (out.name or "", out.merchant_name or "")
            for match in _DATE_TOKEN.finditer(text)
            if match.group("date") in expected_dates
        ),
        None,
    )
    if not date_token:
        return None
    return {
        "kind": "one_sided_structured_card_repayment",
        "out_provider_detail": _provider_detail(out),
        "in_provider_detail": _provider_detail(inn),
        "in_signature": _normalized_signature(inn),
        "receipt_date_token": date_token,
    }


def _approved(pair):
    try:
        decision = json.loads(pair.decision_evidence or "{}")
        return isinstance(decision, dict) and decision.get("remember") is True
    except ValueError:
        return False


def _approved_routes(db):
    """Index opted-in routes once per detection pass. Machine decisions never train it."""
    out, inn = aliased(Transaction), aliased(Transaction)
    history = (db.query(TransferPair, out, inn)
               .join(out, out.id == TransferPair.txn_out_id)
               .join(inn, inn.id == TransferPair.txn_in_id)
               .filter(TransferPair.confirmed.is_(True), TransferPair.detected_by != "auto_confirmed"))
    exact, variable = set(), set()
    for pair, debit, credit in history:
        if not _approved(pair):
            continue
        route = (debit.account_id, credit.account_id, _normalized_signature(credit))
        exact.add((*route, _normalized_signature(debit)))
        if pair.detected_by == "manual":
            variable.add((*route, _bounded_reference_signature(debit)))
    return exact, variable


def _route_evidence(routes, out, inn):
    exact, variable = routes
    debit, credit = _normalized_signature(out), _normalized_signature(inn)
    if not debit or not credit:
        return None
    route = (out.account_id, inn.account_id, credit)
    if (*route, debit) in exact:
        return {"kind": "confirmed_route_signature", "out_signature": debit, "in_signature": credit}
    # Only a bounded REF #### may vary, and only on the structured outflow.
    prefix = _bounded_reference_signature(out)
    if (prefix and (*route, prefix) in variable
            and _has_structured_transfer_evidence(out) and not _has_structured_transfer_evidence(inn)):
        return {
            "kind": "confirmed_route_stable_leg",
            "stable_leg": "in",
            "variable_leg": "out",
            "variable_format": "bounded_ref_4",
            "out_provider_detail": _provider_detail(out),
        }
    return None


def _shared_reference(out, inn):
    def reference(t):
        try:
            value = json.loads(t.raw_json or "{}")["payment_meta"]["reference_number"]
            return value.strip() if isinstance(value, str) else ""
        except (ValueError, KeyError, TypeError):
            return ""
    ref = reference(out)
    return len(ref) >= 8 and len(set(ref)) > 2 and ref == reference(inn)


def _auto_confirmation_evidence(
    db: Session, out: Transaction, inn: Transaction, routes
) -> dict[str, str] | None:
    """Return auditable high-confidence evidence, or abstain.

    Amount/date proximity and one row's free-form wording deliberately never get
    here.  A qualifying pair needs independent structured evidence on both legs,
    or a precise route that a person has previously confirmed.
    """
    try:
        validate_pair(db, out, inn, max_gap_days=3)
    except ValueError:
        return None
    if (_has_structured_transfer_evidence(out) and _has_structured_transfer_evidence(inn)
            and (_shared_reference(out, inn) or
                 (_provider_card_payment_detail(out) and _provider_card_payment_detail(inn)
                  and _is_evidence_qualified_card_repayment(db, out, inn)))):
        return {
            "kind": "two_sided_structured",
            "out_provider_detail": _provider_detail(out),
            "in_provider_detail": _provider_detail(inn),
        }
    return _route_evidence(routes, out, inn) or _one_sided_structured_card_repayment_evidence(db, out, inn)


def _paired_ids(db: Session) -> set[int]:
    rows = db.execute(select(TransferPair.txn_out_id, TransferPair.txn_in_id)).all()
    out: set[int] = set()
    for a, b in rows:
        out.add(a)
        out.add(b)
    return out


def _rejected_pairs(db: Session) -> set[tuple[int, int]]:
    """Combinations the user has explicitly unpaired."""
    rows = db.execute(
        select(RejectedTransferPair.txn_out_id, RejectedTransferPair.txn_in_id)
    ).all()
    return {(a, b) for a, b in rows}


def reject_pair(db: Session, txn_out_id: int, txn_in_id: int) -> None:
    """Remember that these two transactions are not a transfer.

    Detection is re-run after every sync, so without this an unpaired
    false positive simply comes back.
    """
    exists = (
        db.query(RejectedTransferPair)
        .filter(
            RejectedTransferPair.txn_out_id == txn_out_id,
            RejectedTransferPair.txn_in_id == txn_in_id,
        )
        .first()
    )
    if not exists:
        db.add(RejectedTransferPair(txn_out_id=txn_out_id, txn_in_id=txn_in_id))


def unreject_pair(db: Session, txn_a_id: int, txn_b_id: int) -> None:
    """Forget a rejection, in either direction (used when manually pairing)."""
    db.query(RejectedTransferPair).filter(
        or_(
            and_(
                RejectedTransferPair.txn_out_id == txn_a_id,
                RejectedTransferPair.txn_in_id == txn_b_id,
            ),
            and_(
                RejectedTransferPair.txn_out_id == txn_b_id,
                RejectedTransferPair.txn_in_id == txn_a_id,
            ),
        )
    ).delete(synchronize_session=False)


def validate_pair(
    db: Session,
    txn_a: Transaction | None,
    txn_b: Transaction | None,
    *,
    max_gap_days: int = MAX_POSTING_GAP_DAYS,
) -> tuple[Transaction, Transaction]:
    """Validate source evidence and return it in outflow/inflow order.

    A confirmation is an accounting decision, so automatic detection and manual
    pairing intentionally share the same strict evidence boundary.  Unknown
    currency is not assumed to be USD (or to match another unknown currency).
    """
    if not txn_a or not txn_b:
        raise ValueError("transaction not found")
    if not all(is_spending_account(db.get(Account, t.account_id)) for t in (txn_a, txn_b)):
        raise ValueError("investment or unclassified accounts cannot form spending transfers")
    if txn_a.id == txn_b.id:
        raise ValueError("transfer pair must use two different transactions")
    if txn_a.pending or txn_b.pending:
        raise ValueError("pending transactions cannot form a transfer pair")
    if txn_a.amount is None or txn_b.amount is None:
        raise ValueError("transfer pair amounts are required")
    if txn_a.amount > 0 and txn_b.amount < 0:
        out, inn = txn_a, txn_b
    elif txn_b.amount > 0 and txn_a.amount < 0:
        out, inn = txn_b, txn_a
    else:
        raise ValueError("transfer pair amounts must be nonzero, opposite, and equal")
    if out.amount + inn.amount != 0:
        raise ValueError("transfer pair amounts must be opposite and equal")
    if out.account_id == inn.account_id:
        raise ValueError("transfer pair must span two accounts")

    if not _active_linked_accounts(db, out, inn):
        raise ValueError("transfer pair must use active linked accounts")

    annotations = {a.transaction_id: a for a in db.query(TransactionAnnotation).filter(
        TransactionAnnotation.transaction_id.in_([out.id, inn.id])
    )}
    if any(a.payment_kind is not None for a in annotations.values()):
        raise ValueError("Reset payment treatment before pairing")
    ann = annotations.get(inn.id)
    if (ann and ann.refund_status in ("confirmed", "likely")) or (
        _plaid_refund_code(inn) and not (ann and ann.refund_status == "not_refund")
    ):
        raise ValueError("Resolve refund before pairing")
    if {out.id, inn.id} & active_duplicate_ids(db):
        raise ValueError("Cannot pair a suppressed duplicate")
    gap = (inn.date - out.date).days
    if gap < 0:
        card_repayment = _is_evidence_qualified_card_repayment(db, out, inn)
        generic_structured = _has_structured_transfer_evidence(out) and _has_structured_transfer_evidence(inn)
        if not (card_repayment or generic_structured):
            raise ValueError("transfer outflow must post on or before its inflow")
        allowed_gap = CARD_PAYMENT_REVERSE_GAP_DAYS if card_repayment else max_gap_days
        if abs(gap) > allowed_gap:
            raise ValueError(
                f"transfer posting dates must be within {allowed_gap} days"
            )
    elif gap > max_gap_days:
        raise ValueError(f"transfer posting dates must be within {max_gap_days} days")

    out_account = db.get(Account, out.account_id)
    in_account = db.get(Account, inn.account_id)
    out_currency = transaction_currency(out, out_account) if out_account else None
    in_currency = transaction_currency(inn, in_account) if in_account else None
    if not out_currency or not in_currency:
        raise ValueError("transfer pair currencies must be known and match")
    if out_currency != in_currency:
        raise ValueError("transfer pair currencies must match")
    return out, inn


def _eligible_pairs(db, txns, window_days):
    """Enumerate unpaired, date-ordered transactions within the evidence window."""
    rejected = _rejected_pairs(db)
    credits = defaultdict(list)
    for txn in txns:
        if txn.amount < 0:
            credits[-txn.amount].append(txn)

    radius = timedelta(days=max(window_days, CARD_PAYMENT_REVERSE_GAP_DAYS))
    by_date = attrgetter("date")
    for debit in txns:
        matches = credits.get(debit.amount)
        if not matches:
            continue
        lo = bisect_left(matches, debit.date - radius, key=by_date)
        hi = bisect_right(matches, debit.date + radius, key=by_date)
        for credit in matches[lo:hi]:
            if debit.account_id == credit.account_id or (debit.id, credit.id) in rejected:
                continue
            try:
                yield validate_pair(db, debit, credit, max_gap_days=window_days)
            except ValueError:
                continue


def _mutual_matches(db, txns, window_days, *, closest):
    choices = defaultdict(list)
    for debit, credit in _eligible_pairs(db, txns, window_days):
        choices[debit.id].append(credit)
        choices[credit.id].append(debit)

    def unique(txn):
        options = choices.get(txn.id, [])
        if closest and len(options) > 1:
            gap = min(abs(t.date - txn.date) for t in options)
            options = [t for t in options if abs(t.date - txn.date) == gap]
        return options[0] if len(options) == 1 else None

    best = {t.id: unique(t) for t in txns if t.id in choices}
    for debit in txns:
        credit = best.get(debit.id)
        if debit.amount > 0 and credit and best[credit.id] is debit:
            yield debit, credit


def delayed_matches(db, ids):
    """A manual suggestion must remain unique across the entire allowed window."""
    if not ids:
        return {}
    rows = spending_activity(db.query(Transaction)).filter(Transaction.id.in_(ids)).order_by(Transaction.date, Transaction.id).all()
    return {a.id: b.id for a, b in _mutual_matches(db, rows, MAX_POSTING_GAP_DAYS, closest=False)}


def detect_candidates(db: Session, window_days: int = 3, *, commit=True) -> list[TransferPair]:
    """Suggest mutually closest pairs. Confirmation has a separate evidence threshold."""
    excluded = _paired_ids(db) | active_duplicate_ids(db)
    rows = spending_activity(db.query(Transaction)).filter(Transaction.pending.is_(False)).order_by(Transaction.date, Transaction.id)
    txns = [t for t in rows if t.id not in excluded]
    routes = _approved_routes(db)
    created = []
    for out_txn, match in _mutual_matches(db, txns, window_days, closest=True):
        evidence = _auto_confirmation_evidence(db, out_txn, match, routes)
        pair = TransferPair(
            txn_out_id=out_txn.id,
            txn_in_id=match.id,
            detected_by="auto_confirmed" if evidence else "auto",
            confirmed=bool(evidence),
            decision_evidence=json.dumps(evidence or {}),
        )
        db.add(pair)
        created.append(pair)

    db.flush()
    if commit and created:
        db.commit()
    return created


def revalidate_auto_confirmed_pairs(db: Session) -> int:
    """Remove automatic decisions whose imported source evidence no longer holds."""
    routes = _approved_routes(db)
    invalidated = 0
    pairs = db.query(TransferPair).filter(
        TransferPair.detected_by == "auto_confirmed", TransferPair.confirmed == True  # noqa: E712
    ).all()
    for pair in pairs:
        out = db.get(Transaction, pair.txn_out_id)
        inn = db.get(Transaction, pair.txn_in_id)
        try:
            if not out or not inn:
                raise ValueError("source transaction removed")
            if not _auto_confirmation_evidence(db, out, inn, routes):
                raise ValueError("automatic evidence no longer qualifies")
        except ValueError:
            db.delete(pair)
            invalidated += 1
    if invalidated:
        db.commit()
    return invalidated


def clear_auto_pairs(db: Session, *, commit=True) -> int:
    """Delete unconfirmed auto-detected pairs. Confirmed and manual pairs stay.

    Lets a re-detect discard stale guesses (e.g. after the matching rules change
    or a new account is linked) without touching anything the user has vetted.
    """
    deleted = (
        db.query(TransferPair)
        .filter(TransferPair.detected_by == "auto", TransferPair.confirmed == False)  # noqa: E712
        .delete(synchronize_session=False)
    )
    db.flush()
    if commit:
        db.commit()
    return int(deleted or 0)


def manual_pair(db: Session, txn_a_id: int, txn_b_id: int, *, remember=False) -> TransferPair:
    a = db.get(Transaction, txn_a_id)
    b = db.get(Transaction, txn_b_id)
    out, inn = validate_pair(db, a, b)

    paired = _paired_ids(db)
    if out.id in paired or inn.id in paired:
        raise ValueError("one or both transactions already paired")

    unreject_pair(db, out.id, inn.id)

    pair = TransferPair(
        txn_out_id=out.id,
        txn_in_id=inn.id,
        detected_by="manual",
        decision_evidence=json.dumps({"remember": remember}),
        confirmed=True,
    )
    db.add(pair)
    db.commit()
    db.refresh(pair)
    return pair


def confirm_pair(db: Session, pair: TransferPair, *, remember=False) -> TransferPair:
    """Confirm an existing candidate only while its source evidence is valid."""
    out = db.get(Transaction, pair.txn_out_id)
    inn = db.get(Transaction, pair.txn_in_id)
    validate_pair(db, out, inn)

    if pair.confirmed:
        raise ValueError("Already confirmed")
    pair.decision_evidence = json.dumps({"remember": remember})
    pair.confirmed = True
    db.commit()
    db.refresh(pair)
    return pair


def transfer_txn_ids(db: Session) -> set[int]:
    """All transaction ids that are part of a transfer pair (either side)."""
    return _paired_ids(db)
