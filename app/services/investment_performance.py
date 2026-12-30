"""Investment flow arithmetic. Call only with verified, complete evidence."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Flow:
    account_id: int
    date: date
    value: Decimal
    direction: str
    counterpart_account_id: int | None = None
    pair_id: str | None = None


def account_performance(opening: Decimal, closing: Decimal, flows: list[Flow], selected: set[int]):
    """Use only source-validated amounts and complete windows; callers own coverage checks."""
    if not selected or not opening.is_finite() or not closing.is_finite():
        raise ValueError('valid values and account scope required')
    pairs = {}
    for flow in flows:
        if not flow.value.is_finite() or flow.value < 0 or flow.direction not in ('in', 'out'):
            raise ValueError('invalid flow')
        if (flow.counterpart_account_id is None) != (flow.pair_id is None):
            raise ValueError('a counterpart requires a verified pair')
        if flow.pair_id is not None:
            pairs.setdefault(flow.pair_id, []).append(flow)
    for legs in pairs.values():
        if (len(legs) != 2 or legs[0].account_id == legs[1].account_id
            or legs[0].account_id != legs[1].counterpart_account_id
            or legs[1].account_id != legs[0].counterpart_account_id
            or legs[0].direction == legs[1].direction or legs[0].value != legs[1].value):
            raise ValueError('incomplete or inconsistent transfer evidence')
    deposits = withdrawals = Decimal(0)
    for flow in flows:
        if flow.account_id not in selected or flow.counterpart_account_id in selected:
            continue
        if flow.direction == 'in':
            deposits += flow.value
        else:
            withdrawals += flow.value
    capital = opening + deposits - withdrawals
    return {'deposits': deposits, 'withdrawals': withdrawals, 'capital': capital, 'gain': closing - capital}

# Reporting below deliberately describes provider activity as an estimate: a
# successful request establishes a requested window, not complete source history.
import json
from datetime import timedelta
from sqlalchemy import or_, text
from app.models.models import (Account, Item, InvestmentActivity, InvestmentActivityDecision,
    InvestmentActivityWindow, InvestmentSyncState, InvestmentTransferDecision, InvestmentValuation)
from app.services.investment_sync import selected_investment_accounts


def _raw(row):
    try:
        value = json.loads(row.raw_json)
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def _eligible(row):
    raw = _raw(row)
    if raw.get('iso_currency_code') != 'USD' or raw.get('unofficial_currency_code'):
        return False
    if raw.get('pending') not in (None, False) or str(raw.get('status') or '').lower() in {'pending', 'cancelled', 'canceled'}:
        return False
    return not raw.get('cancel_transaction_id') and row.amount is not None and row.amount.is_finite()


def classify_activity(row):
    """Apply only recognized Plaid cash signs; leave unusual activity reviewable."""
    if not _eligible(row):
        return 'review'
    raw = _raw(row)
    kind = (row.type or '').strip().lower()
    subtype = str(raw.get('subtype') or '').strip().lower().replace(' ', '_')
    if kind == 'buy' and subtype == 'contribution':
        return 'deposit' if row.amount > 0 else 'review'
    if kind == 'cash' and subtype in {'deposit', 'contribution'} and row.amount < 0:
        return 'deposit'
    if kind == 'cash' and subtype in {'withdrawal', 'distribution'} and row.amount > 0:
        return 'withdrawal'
    if kind in {'buy', 'sell', 'fee'}:
        return 'internal'
    if kind == 'cash' and subtype in {'dividend', 'interest', 'capital_gain', 'capital_gains',
                                     'reinvest', 'reinvestment', 'reinvested_dividend', 'fee'}:
        return 'internal'
    return 'review'


def _activity_override_allowed(row, classification):
    if not _eligible(row):
        return False
    kind = (row.type or '').lower()
    # A security transfer needs separately verified transfer value; Plaid's
    # amount alone does not establish a cash-equivalent external flow.
    if kind == 'transfer' and row.security_id is not None:
        return False
    if classification == 'internal':
        return True
    if classification == 'deposit':
        return (kind in {'cash', 'transfer'} and row.amount < 0) or (kind == 'buy' and row.amount > 0)
    if classification == 'withdrawal':
        return kind in {'cash', 'transfer'} and row.amount > 0
    return False


def _reviewed_transfer_candidate(db, row, decisions_by_activity=None):
    if row is None or row.is_removed or not _eligible(row):
        return None, None
    if decisions_by_activity is None:
        decisions = db.query(InvestmentActivityDecision).filter_by(activity_id=row.id, status='active').all()
    else:
        decisions = decisions_by_activity.get(row.id, [])
    if decisions:
        if len(decisions) != 1 or decisions[0].activity_revision != row.revision or not _activity_override_allowed(row, decisions[0].classification):
            return None, None
        return decisions[0].classification, decisions[0].id
    classification = classify_activity(row)
    raw = _raw(row)
    if classification == 'review' and row.security_id is None and ((row.type or '').lower() == 'transfer' or
        ((row.type or '').lower() == 'cash' and str(raw.get('subtype') or '').lower() == 'transfer')):
        classification = 'withdrawal' if row.amount > 0 else 'deposit' if row.amount < 0 else 'review'
    return classification, None


def _valid_transfer_decision(db, decision, outgoing, incoming, decisions_by_activity=None):
    if not outgoing or not incoming or outgoing.account_id == incoming.account_id:
        return False
    if outgoing.is_removed or incoming.is_removed or outgoing.revision != decision.outgoing_revision or incoming.revision != decision.incoming_revision:
        return False
    out_kind, out_review = _reviewed_transfer_candidate(db, outgoing, decisions_by_activity)
    in_kind, in_review = _reviewed_transfer_candidate(db, incoming, decisions_by_activity)
    return (out_kind == 'withdrawal' and in_kind == 'deposit' and
            out_review == decision.outgoing_activity_decision_id and in_review == decision.incoming_activity_decision_id)


def _merge_windows(windows):
    result = []
    for start, end in sorted(windows):
        if result and (start <= result[-1][1] or (result[-1][1] != date.max and start == result[-1][1] + timedelta(days=1))):
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return result


def investment_performance_report(db, start_date=None, end_date=None, account_ids=None, tax_filter='all'):
    accounts = selected_investment_accounts(db, account_ids, tax_filter)
    scope = {a.id: a for a in accounts}
    revision = db.scalar(text('SELECT version FROM ledger_revision WHERE id=1'))
    result = {'status':'unavailable', 'history_verified':False, 'revision':revision,
        'qualification':'Estimates use Plaid-reported activity and observed balances. Activity may be missing, transfers may be unrecognized, balances may be cached, and duplicate linked accounts may be counted twice. Requested dates do not prove complete history.',
        'flow_start_date':None, 'flow_end_date':None, 'start_date':None, 'end_date':None,
        'opening_value':None, 'closing_value':None, 'deposits':None, 'withdrawals':None,
        'net_contributions':None, 'gain_net_contributions':None, 'gain':None,
        'reasons':[], 'activity':[], 'transfer_suggestions':[], 'transfer_suggestions_truncated':False,
        'transfer_decisions':[]}
    if not accounts:
        result['reasons'].append('No investment accounts match this selection.')
        return result
    common = None
    for account in accounts:
        item = db.get(Item, account.item_id)
        state = db.get(InvestmentSyncState, account.item_id)
        try:
            covered_accounts = json.loads(state.account_ids_json) if state else []
        except (TypeError, ValueError):
            covered_accounts = []
        if not item or item.status != 'active' or not state or state.status != 'success' or not state.last_success_at or account.id not in covered_accounts or account.currency != 'USD':
            result['reasons'].append(f'{account.name}: current USD investment activity is unavailable or the account was absent from the latest response.')
            return result
        windows = [(w.start_date,w.end_date) for w in db.query(InvestmentActivityWindow).filter_by(account_id=account.id).all()]
        if state.window_start and state.window_end:
            windows.append((state.window_start,state.window_end))
        windows = _merge_windows(windows)
        common = windows if common is None else _merge_windows([(max(a,c),min(b,d)) for a,b in common for c,d in windows if max(a,c) <= min(b,d)])
    if not common:
        result['reasons'].append('No common requested activity window is available for these accounts.')
        return result
    if start_date is None:
        start_date, end_date = common[-1]
    elif not any(start <= start_date and end >= end_date for start,end in common):
        result['reasons'].append('The selected dates extend beyond the requested activity history for at least one account.')
        return result
    result['flow_start_date'], result['flow_end_date'] = str(start_date), str(end_date)
    low = max(date.min, start_date - timedelta(days=min(14, (start_date-date.min).days)))
    high = min(date.max, end_date + timedelta(days=min(14, (date.max-end_date).days)))
    rows = (db.query(InvestmentActivity).filter(InvestmentActivity.account_id.in_(scope), InvestmentActivity.is_removed.is_(False),
            InvestmentActivity.date >= low, InvestmentActivity.date <= high).order_by(InvestmentActivity.date, InvestmentActivity.id).all())
    row_by_id = {r.id:r for r in rows}
    decisions_by_activity = {}
    for d in db.query(InvestmentActivityDecision).filter_by(status='active').all():
        decisions_by_activity.setdefault(d.activity_id, []).append(d)
    transfer_decisions = db.query(InvestmentTransferDecision).filter_by(status='active').all()
    locked = {x for d in transfer_decisions for x in (d.outgoing_id,d.incoming_id)}
    classifications = {}
    issues = []
    for row in rows:
        inside = start_date <= row.date <= end_date
        raw = _raw(row)
        classification = classify_activity(row)
        choices = decisions_by_activity.get(row.id, [])
        stale = False
        if choices:
            if len(choices) == 1 and choices[0].activity_revision == row.revision and _activity_override_allowed(row, choices[0].classification):
                classification = choices[0].classification
            else:
                stale = True; classification = 'review'
        classifications[row.id] = classification
        if inside:
            result['activity'].append({'id':row.id, 'account_id':row.account_id, 'account_name':scope[row.account_id].nickname or scope[row.account_id].name,
                'date':str(row.date), 'name':raw.get('name') or row.type, 'type':row.type, 'subtype':raw.get('subtype'),
                'amount':float(row.amount), 'currency':raw.get('iso_currency_code'), 'classification':classification,
                'decision_id':choices[0].id if len(choices)==1 else None, 'decision_stale':stale,
                'can_undo_decision':row.id not in locked,
                'reviewable':_eligible(row) and row.id not in locked,
                'allowed_classifications':[c for c in ('deposit','withdrawal','internal') if _activity_override_allowed(row,c)]})
    excluded, active_pairs, separate = set(), [], set()
    for decision in transfer_decisions:
        outgoing = row_by_id.get(decision.outgoing_id) or db.get(InvestmentActivity, decision.outgoing_id)
        incoming = row_by_id.get(decision.incoming_id) or db.get(InvestmentActivity, decision.incoming_id)
        if not outgoing or not incoming or not any(x.account_id in scope and start_date <= x.date <= end_date for x in (outgoing,incoming)):
            continue
        valid = _valid_transfer_decision(db,decision,outgoing,incoming,decisions_by_activity)
        def name(row):
            account = db.get(Account, row.account_id)
            return (account.nickname or account.name) if account else 'Unknown account'
        result['transfer_decisions'].append({'id':decision.id, 'decision':decision.decision, 'stale':not valid,
            'outgoing_id':outgoing.id, 'incoming_id':incoming.id, 'outgoing_date':str(outgoing.date), 'incoming_date':str(incoming.date),
            'outgoing_account':name(outgoing), 'incoming_account':name(incoming),
            'outgoing_amount':float(abs(outgoing.amount)), 'incoming_amount':float(abs(incoming.amount))})
        if not valid:
            issues.append('A reviewed transfer changed; undo and review it again.')
            continue
        separate.add((outgoing.id,incoming.id))
        if decision.decision == 'same_transfer':
            active_pairs.append((outgoing,incoming))
            if abs(outgoing.amount) != abs(incoming.amount) and outgoing.account_id in scope and incoming.account_id in scope:
                difference = abs(abs(outgoing.amount) - abs(incoming.amount))
                result['reasons'].append(f'The confirmed transfer amounts differ by ${difference:.2f}; the difference affects estimated gain.')
            # The confirmation also supplies direction for an otherwise generic
            # transfer, including when the user views only one of the accounts.
            if outgoing.id in classifications: classifications[outgoing.id] = 'withdrawal'
            if incoming.id in classifications: classifications[incoming.id] = 'deposit'
            if outgoing.account_id in scope and incoming.account_id in scope:
                if start_date <= outgoing.date <= end_date and start_date <= incoming.date <= end_date:
                    excluded.update((outgoing.id,incoming.id))
                else:
                    issues.append('A transfer is in transit across the selected activity dates.')
    for record in result['activity']:
        if record['id'] in excluded:
            record['classification'] = 'internal_transfer'
        else:
            record['classification'] = classifications[record['id']]
            if record['classification'] == 'review':
                issues.append(f"{record['account_name']}: activity needs review, has changed, or cannot yet be valued.")
    # The provider's requested window may have been temporarily incomplete.
    # A previously seen event disappearing is not evidence of a zero flow.
    removed = db.query(InvestmentActivity).filter(InvestmentActivity.account_id.in_(scope),
        InvestmentActivity.is_removed.is_(True), InvestmentActivity.date >= start_date,
        InvestmentActivity.date <= end_date).all()
    for row in removed:
        raw = _raw(row)
        issues.append(f'{scope[row.account_id].name}: previously reported activity is absent from the latest retrieval and cannot yet be reconciled.')
        result['activity'].append({'id':row.id, 'account_id':row.account_id,
            'account_name':scope[row.account_id].nickname or scope[row.account_id].name,
            'date':str(row.date), 'name':raw.get('name') or row.type, 'type':row.type,
            'subtype':raw.get('subtype'), 'amount':float(row.amount), 'currency':raw.get('iso_currency_code'),
            'classification':'no longer reported', 'decision_id':None, 'decision_stale':False,
            'can_undo_decision':True, 'reviewable':False, 'allowed_classifications':[]})
    candidates_out, candidates_in = [], []
    for row in rows:
        if row.id in excluded:
            continue
        direction, _ = _reviewed_transfer_candidate(db,row,decisions_by_activity)
        if direction == 'withdrawal': candidates_out.append(row)
        if direction == 'deposit': candidates_in.append(row)
    for outgoing in candidates_out:
        for incoming in candidates_in:
            if outgoing.account_id == incoming.account_id or (outgoing.id,incoming.id) in separate:
                continue
            if not (start_date <= outgoing.date <= end_date or start_date <= incoming.date <= end_date):
                continue
            if abs((outgoing.date-incoming.date).days) > 14 and abs(outgoing.amount) != abs(incoming.amount):
                continue
            if len(result['transfer_suggestions']) >= 100:
                result['transfer_suggestions_truncated'] = True
                continue
            result['transfer_suggestions'].append({'outgoing_id':outgoing.id, 'incoming_id':incoming.id,
                'amount':float(abs(outgoing.amount)), 'outgoing_amount':float(abs(outgoing.amount)),
                'incoming_amount':float(abs(incoming.amount)), 'outgoing_date':str(outgoing.date), 'incoming_date':str(incoming.date),
                'outgoing_account':scope[outgoing.account_id].nickname or scope[outgoing.account_id].name,
                'incoming_account':scope[incoming.account_id].nickname or scope[incoming.account_id].name})
    if result['transfer_suggestions'] or result['transfer_suggestions_truncated']:
        issues.append('Possible transfers between selected accounts need review.')
    # One economic contribution can be represented as both a cash credit and a buy.
    for cash in rows:
        if (cash.type or '').lower() != 'cash' or classify_activity(cash) != 'deposit': continue
        for buy in rows:
            if (buy.type or '').lower() != 'buy' or classify_activity(buy) != 'deposit': continue
            if cash.account_id == buy.account_id and abs(cash.amount) == abs(buy.amount) and abs((cash.date-buy.date).days) <= 1:
                if not (decisions_by_activity.get(cash.id) and classifications[cash.id] == 'internal') and not (decisions_by_activity.get(buy.id) and classifications[buy.id] == 'internal'):
                    if start_date <= cash.date <= end_date or start_date <= buy.date <= end_date:
                        issues.append('A cash credit and contribution purchase may represent the same contribution.')
    if issues:
        result['status'] = 'needs_review'; result['reasons'] = list(dict.fromkeys(issues))
        return result
    inside = [row for row in rows if start_date <= row.date <= end_date and row.id not in excluded]
    def flows(subset):
        deposits = sum((abs(r.amount) for r in subset if classifications[r.id] == 'deposit'), Decimal(0))
        withdrawals = sum((abs(r.amount) for r in subset if classifications[r.id] == 'withdrawal'), Decimal(0))
        return deposits, withdrawals
    deposits, withdrawals = flows(inside)
    result.update(deposits=float(deposits), withdrawals=float(withdrawals), net_contributions=float(deposits-withdrawals), status='partial')
    valuation_maps = []
    for account in accounts:
        vals = db.query(InvestmentValuation).filter(InvestmentValuation.account_id == account.id,
            InvestmentValuation.as_of_date >= start_date, InvestmentValuation.as_of_date <= end_date,
            InvestmentValuation.currency == 'USD', InvestmentValuation.value.is_not(None)).all()
        valuation_maps.append({v.as_of_date:v.value for v in vals})
    dates = sorted(set.intersection(*(set(v) for v in valuation_maps)))
    if len(dates) < 2:
        result['reasons'].append('Two comparable observed valuations are required for a gain estimate.')
        return result
    first, last = dates[0], dates[-1]
    opening = sum((v[first] for v in valuation_maps), Decimal(0))
    closing = sum((v[last] for v in valuation_maps), Decimal(0))
    result.update(start_date=str(first), end_date=str(last), opening_value=float(opening), closing_value=float(closing))
    if any(row.date in (first,last) for row in rows):
        result['reasons'].append('Activity on a valuation date cannot be ordered relative to the observation.')
        return result
    for outgoing,incoming in active_pairs:
        if outgoing.account_id in scope and incoming.account_id in scope and any(min(outgoing.date,incoming.date) <= boundary < max(outgoing.date,incoming.date) for boundary in (first,last)):
            result['reasons'].append('A transfer is in transit across an observation date.')
            return result
    gain_deposits, gain_withdrawals = flows([r for r in inside if first < r.date < last])
    net = gain_deposits-gain_withdrawals
    result.update(gain_net_contributions=float(net), gain=float(closing-opening-net), status='estimated')
    return result
