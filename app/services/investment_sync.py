"""Atomic, opt-in investment ingestion. Never writes the spending ledger."""
import json
from datetime import date, timedelta, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_, select
from sqlalchemy.dialects.sqlite import insert

from app.core.time import utcnow
from app.models.models import (Account, Item, InvestmentSecurity, InvestmentHolding,
                               InvestmentActivity, InvestmentValuation, InvestmentSyncState, InvestmentExposure,
                               InvestmentActivityDecision, InvestmentTransferDecision, InvestmentActivityWindow)
from app.services.plaid_client import PlaidClient
from app.services.security import decrypt_token

INVESTMENT_TYPES = {'investment', 'brokerage'}


def validate_window(start, end):
    if not isinstance(start, date) or not isinstance(end, date) or start > end or (end-start).days >= 730:
        raise ValueError('investment window must be ordered and at most 730 inclusive days')


def encoded(value):
    return json.dumps(value, default=str, sort_keys=True, allow_nan=False)


def number(value, *, required=False):
    if value is None:
        if required:
            raise ValueError('required numeric value missing')
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('invalid numeric investment value') from None
    if not result.is_finite() or abs(result) >= Decimal('1e16'):
        raise ValueError('nonfinite or overflowing investment value')
    return result


def identifier(value):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError('invalid investment identifier')
    return value


def currency(row):
    if row.get('unofficial_currency_code'):
        return 'UNOFFICIAL'
    value = row.get('iso_currency_code')
    return value.strip().upper() if isinstance(value, str) and value.strip() else None


class InvestmentSyncService:
    def __init__(self, client=None):
        self.client = client or PlaidClient()

    def sync_item(self, db, item_id, start, end, *, reconcile_missing=True):
        validate_window(start, end)
        item = db.get(Item, item_id)
        if item is None or item.status != 'active':
            raise ValueError('active investment item not found')
        # Atomic acquisition, including the first run, across service instances.
        db.execute(insert(InvestmentSyncState).values(item_id=item_id, status='never', account_ids_json='[]')
                   .on_conflict_do_nothing(index_elements=['item_id']))
        acquired = db.query(InvestmentSyncState).filter(
            InvestmentSyncState.item_id == item_id, InvestmentSyncState.status != 'running'
        ).update({'status':'running', 'last_attempt_at':utcnow()}, synchronize_session=False)
        if not acquired:
            db.rollback()
            raise ValueError('investment sync already running')
        db.commit()
        try:
            token = decrypt_token(item.access_token_encrypted)
            holdings = self.client.get_investment_holdings(token)
            activity = self.client.get_investment_transactions(token, start, end)
            now = utcnow()
            self._apply(db, item_id, holdings, activity, start, end, now, reconcile_missing=reconcile_missing)
            state = db.get(InvestmentSyncState, item_id)
            state.status = 'success'; state.last_success_at = now; state.error_type = None
            state.window_start = start; state.window_end = end
            for account_id in json.loads(state.account_ids_json):
                db.execute(insert(InvestmentActivityWindow).values(account_id=account_id, start_date=start,
                           end_date=end, observed_at=now).on_conflict_do_update(
                           index_elements=['account_id', 'start_date', 'end_date'], set_={'observed_at': now}))
            db.commit()
        except Exception as exc:
            db.rollback()
            state = db.get(InvestmentSyncState, item_id)
            state.status = 'error'; state.error_type = type(exc).__name__[:128]
            db.commit()
            raise
        return {'status':'success', 'item_id':item_id, 'start_date':str(start), 'end_date':str(end)}

    def _apply(self, db, item_id, holdings, activity, start, end, now, *, reconcile_missing=True):
        # Missing collection keys are not empty successful snapshots.
        for payload, keys in [(holdings, ('accounts','holdings','securities')),
                              (activity, ('investment_transactions','securities'))]:
            if any(not isinstance(payload.get(k), list) for k in keys):
                raise ValueError('incomplete investment response')
        securities = {}
        for raw in holdings['securities'] + activity['securities']:
            key = identifier(raw.get('security_id'))
            if key in securities and securities[key] != raw:
                raise ValueError('conflicting investment security identity')
            securities[key] = raw
        accounts = {}
        seen = set()
        for raw in holdings['accounts']:
            key = identifier(raw.get('account_id'))
            if key in seen:
                raise ValueError('duplicate investment account')
            seen.add(key)
            kind = str(raw.get('type') or '').strip().lower()
            if kind in {'depository','credit','loan','payment'}:
                continue  # Mixed Item: never refresh bank balances here.
            if kind not in INVESTMENT_TYPES:
                raise ValueError('unknown investment account classification')
            account = db.query(Account).filter_by(plaid_account_id=key).first()
            if account and (account.item_id != item_id or (account.type or '').lower() not in INVESTMENT_TYPES):
                raise ValueError('investment account identity conflict')
            if not account:
                account = Account(plaid_account_id=key, item_id=item_id, name=raw.get('name') or 'Investment', type=kind)
                db.add(account); db.flush()
            balances = raw.get('balances')
            if not isinstance(balances, dict):
                raise ValueError('missing investment balance metadata')
            account.type = kind
            account.name = raw.get('name') or account.name
            account.official_name = raw.get('official_name')
            account.mask = raw.get('mask')
            account.subtype = str(raw['subtype']) if raw.get('subtype') is not None else None
            account.current_balance = number(balances.get('current'))
            account.currency = currency(balances)
            accounts[key] = account
            valuation = db.query(InvestmentValuation).filter_by(account_id=account.id, as_of_date=now.date()).first()
            if not valuation:
                valuation = InvestmentValuation(account_id=account.id, as_of_date=now.date(),
                                                original_raw_json=encoded(raw), revision=1)
                db.add(valuation)
            elif valuation.raw_json != encoded(raw):
                valuation.revision += 1
            valuation.raw_json = encoded(raw)
            valuation.value = account.current_balance; valuation.currency = account.currency; valuation.observed_at = now
        for raw in holdings['securities'] + activity['securities']:
            key = identifier(raw.get('security_id'))
            security = db.get(InvestmentSecurity, key)
            if not security:
                security = InvestmentSecurity(security_id=key); db.add(security)
            security.raw_json = encoded(raw)
            db.flush()
        def security_key(raw, required=False):
            key = raw.get('security_id')
            if key is None and not required:
                return None
            if not db.get(InvestmentSecurity, identifier(key)):
                raise ValueError('unknown investment security')
            return key
        ids = [a.id for a in accounts.values()]
        if ids:
            db.query(InvestmentHolding).filter(InvestmentHolding.account_id.in_(ids)).update({'is_current':False})
        positions = set()
        for raw in holdings['holdings']:
            account = accounts.get(raw.get('account_id'))
            if account is None:
                raise ValueError('holding outside investment accounts')
            key = security_key(raw, True)
            if (account.id,key) in positions:
                raise ValueError('duplicate investment holding')
            positions.add((account.id,key))
            row = db.query(InvestmentHolding).filter_by(account_id=account.id, security_id=key).first()
            if not row:
                row = InvestmentHolding(account_id=account.id, security_id=key); db.add(row)
            row.quantity = number(raw.get('quantity')); row.value = number(raw.get('institution_value'))
            number(raw.get('institution_price'))
            row.currency = currency(raw); row.raw_json = encoded(raw); row.is_current = True; row.observed_at = now
            db.flush()
        received = set()
        for raw in activity['investment_transactions']:
            key = identifier(raw.get('investment_transaction_id'))
            if key in received:
                raise ValueError('duplicate investment activity')
            received.add(key)
            account = accounts.get(raw.get('account_id'))
            if account is None:
                raise ValueError('activity outside investment accounts')
            when = raw.get('date')
            if isinstance(when, str): when = date.fromisoformat(when)
            if not isinstance(when, date) or not start <= when <= end:
                raise ValueError('investment activity outside requested window')
            sec = security_key(raw)
            amount = number(raw.get('amount'), required=True)
            for field in ('quantity','price','fees'): number(raw.get(field))
            if not isinstance(raw.get('type'), str) or not raw['type']:
                raise ValueError('missing investment activity type')
            data = encoded(raw)
            row = db.query(InvestmentActivity).filter_by(provider_id=key).first()
            if row and (row.item_id != item_id or row.account_id != account.id):
                raise ValueError('investment activity identity conflict')
            if not row:
                row = InvestmentActivity(provider_id=key, item_id=item_id, account_id=account.id,
                                         original_raw_json=data, revision=1)
                db.add(row)
            elif row.raw_json != data or row.is_removed:
                row.revision += 1
            row.security_id=sec; row.date=when; row.amount=amount; row.type=raw['type']; row.raw_json=data; row.is_removed=False
            db.flush()
        # Reconcile only accounts present in this complete response and requested dates.
        if ids and reconcile_missing:
            old = db.query(InvestmentActivity).filter(InvestmentActivity.item_id==item_id,
                InvestmentActivity.account_id.in_(ids), InvestmentActivity.date>=start, InvestmentActivity.date<=end,
                InvestmentActivity.is_removed.is_(False)).all()
            for row in old:
                if row.provider_id not in received: row.is_removed=True; row.revision+=1
        db.get(InvestmentSyncState,item_id).account_ids_json=encoded(ids)


def holding_details(holding, security):
    metadata = json.loads(security.raw_json) if security else {}
    raw = json.loads(holding.raw_json)
    def label(key):
        value = metadata.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else None
    try:
        basis = number(raw.get('cost_basis'))
    except ValueError:
        basis = None
    return {'name': label('name'), 'ticker_symbol': label('ticker_symbol'),
            'security_type': label('type'),
            'cost_basis': float(basis) if basis is not None else None}


def selected_investment_accounts(db, account_ids=None, tax_filter='all'):
    query = db.query(Account).filter(Account.type.in_(INVESTMENT_TYPES)).order_by(Account.id)
    if account_ids is not None: query = query.filter(Account.id.in_(account_ids))
    def tax_matches(a):
        subtype = (a.subtype or '').lower()
        if tax_filter == 'all': return True
        if tax_filter == 'roth': return 'roth' in subtype
        if tax_filter == 'tax-deferred': return any(x in subtype for x in ('ira','401','403','retirement','deferred')) and 'roth' not in subtype
        if tax_filter == 'taxable': return subtype in {'brokerage', 'taxable'}
        return False
    return [account for account in query.all() if tax_matches(account)]


def investment_activity_feed(db, start_date=None, end_date=None, account_ids=None, tax_filter='all',
                             trades_only=False, limit=50, offset=0):
    """Return the Plaid-reported activity, including trade details, without changing the ledger."""
    accounts = selected_investment_accounts(db, account_ids, tax_filter)
    by_id = {account.id: account for account in accounts}
    query = (db.query(InvestmentActivity, InvestmentSecurity)
             .outerjoin(InvestmentSecurity, InvestmentActivity.security_id == InvestmentSecurity.security_id)
             .join(Item, InvestmentActivity.item_id == Item.id)
             .filter(InvestmentActivity.account_id.in_(by_id), InvestmentActivity.is_removed.is_(False),
                     Item.status == 'active'))
    if start_date is not None:
        query = query.filter(InvestmentActivity.date >= start_date, InvestmentActivity.date <= end_date)
    if trades_only:
        query = query.filter(InvestmentActivity.type.in_(['buy', 'sell']))
    total = query.count()
    page = query.order_by(InvestmentActivity.date.desc(), InvestmentActivity.id.desc()).limit(limit).offset(offset).all()
    def metadata(raw):
        try:
            result = json.loads(raw)
            return result if isinstance(result, dict) else {}
        except (TypeError, ValueError):
            return {}
    def value(raw, key):
        try:
            result = number(raw.get(key))
            return float(result) if result is not None else None
        except ValueError:
            return None
    rows = []
    for activity, security in page:
        raw, sec = metadata(activity.raw_json), metadata(security.raw_json if security else '{}')
        account = by_id[activity.account_id]
        rows.append({'id': activity.id, 'account_id': activity.account_id,
                     'account_name': account.nickname or account.name, 'date': activity.date.isoformat(),
                     'name': raw.get('name'), 'type': activity.type, 'subtype': raw.get('subtype'),
                     'security_name': sec.get('name'), 'ticker_symbol': sec.get('ticker_symbol'),
                     'quantity': value(raw, 'quantity'), 'price': value(raw, 'price'),
                     'fees': value(raw, 'fees'), 'amount': float(activity.amount),
                     'currency': currency(raw), 'status': raw.get('status')})
    coverage = []
    for account in accounts:
        state = db.get(InvestmentSyncState, account.item_id)
        try:
            latest_accounts = json.loads(state.account_ids_json) if state else []
        except (TypeError, ValueError):
            latest_accounts = []
        coverage.append({'account_id':account.id, 'account_name':account.nickname or account.name,
                         'requested_start_date':str(state.window_start) if state and state.window_start else None,
                         'requested_end_date':str(state.window_end) if state and state.window_end else None,
                         'last_success_at':state.last_success_at.isoformat() if state and state.last_success_at else None,
                         'sync_status':state.status if state else 'never',
                         'in_latest_response':account.id in latest_accounts})
    return {'items': rows, 'total': total, 'limit': limit, 'offset': offset, 'coverage':coverage,
            'has_more': offset + len(rows) < total,
            'history_verified': False,
            'note': 'Activity is limited to records retrieved from Plaid. Requested dates do not guarantee complete provider history.'}


def investment_summary(db, start_date=None, end_date=None, account_ids=None, tax_filter='all'):
    now=utcnow().replace(tzinfo=timezone.utc); accounts=[]; holdings=[]; history=[]; snapshot_dates=[]; total=Decimal(0); complete=True
    for a in selected_investment_accounts(db, account_ids, tax_filter):
        state=db.get(InvestmentSyncState,a.item_id)
        valuations = db.query(InvestmentValuation).filter_by(account_id=a.id)
        latest = valuations.order_by(InvestmentValuation.as_of_date.desc()).first()
        if start_date is not None:
            valuations = valuations.filter(InvestmentValuation.as_of_date >= start_date)
        if end_date is not None:
            valuations = valuations.filter(InvestmentValuation.as_of_date <= end_date)
        observed_window = valuations.order_by(InvestmentValuation.as_of_date.asc()).all()
        valuation = observed_window[-1] if observed_window else None
        if valuation is not None:
            snapshot_dates.append(valuation.as_of_date)
        observed = valuation.observed_at if valuation else None
        successful = state.last_success_at if state else None
        if successful and successful.tzinfo is None:
            successful = successful.replace(tzinfo=timezone.utc)
        if observed and observed.tzinfo is None: observed=observed.replace(tzinfo=timezone.utc)
        coverage='present' if state and a.id in json.loads(state.account_ids_json) else 'missing_from_latest_response'
        value = valuation.value if valuation else None
        value_currency = valuation.currency if valuation else None
        status='missing' if value is None else 'unsupported' if value_currency!='USD' else 'available'
        fresh=bool(observed and successful and state.status=='success'
                   and now-min(observed,successful)<=timedelta(hours=24) and coverage=='present')
        if status!='available' or (valuation is latest and coverage!='present'): complete=False
        else: total+=value
        accounts.append({'account_id':a.id,'name':a.nickname or a.name,'subtype':a.subtype,
                         'value':float(value) if value is not None else None,
                         'currency':value_currency,'valuation_status':status,'coverage':coverage,
                         'freshness':'fresh' if fresh else 'stale' if observed else 'missing',
                         'observed_at':observed.isoformat() if observed else None})
        # Only the latest holdings per security are retained. Never present them
        # as a historical snapshot unless collected with the selected valuation.
        if value is not None:
            holdings.extend({**holding_details(h, security), 'account_id':a.id, 'security_id':h.security_id, 'quantity':float(h.quantity) if h.quantity is not None else None,
                             'value':float(h.value) if h.value is not None else None, 'currency':h.currency, 'observed_at':h.observed_at.isoformat() if h.observed_at else None}
                            for h, security in db.query(InvestmentHolding, InvestmentSecurity).outerjoin(InvestmentSecurity, InvestmentHolding.security_id == InvestmentSecurity.security_id).filter(InvestmentHolding.account_id == a.id, InvestmentHolding.is_current.is_(True), InvestmentHolding.observed_at == valuation.observed_at).all())
        for v in observed_window:
            history.append({'account_id':a.id, 'date':v.as_of_date.isoformat(), 'value':float(v.value) if v.value is not None else None,
                            'currency':v.currency, 'provenance':'observed', 'observed_at':v.observed_at.isoformat() if v.observed_at else None})
    state = 'not_connected' if not accounts else 'empty' if not history else 'available'
    currencies = sorted({x['currency'] for x in accounts if x['currency']})
    observed_dates = [x['date'] for x in history]
    return {'accounts':accounts,'total_value':float(total) if accounts and complete else None,
            'allocation': investment_allocation(db, accounts, holdings),
            'currency': currencies[0] if len(currencies) == 1 else None,
            'holdings':holdings, 'history':history, 'state':state,
            'as_of': {'provenance':'observed' if history else None,
                      'observed_at':max((x['observed_at'] for x in accounts if x['observed_at']), default=None)},
            'snapshot_start_date': min(snapshot_dates).isoformat() if snapshot_dates else None,
            'snapshot_end_date': max(snapshot_dates).isoformat() if snapshot_dates else None,
            'effective_range': {'start_date': start_date.isoformat() if start_date else None, 'end_date': end_date.isoformat() if end_date else None},
            'gain':None, 'history_coverage':'observed_only','duplicate_account_coverage':'unverified',
            'completeness':'complete' if complete else 'partial',
            'first_observed_date':min(observed_dates) if observed_dates else None,
            'last_observed_date':max(observed_dates) if observed_dates else None}


def investment_allocation(db, accounts, holdings):
    """Value-weight explicit exposure; never infer exposure from instrument type."""
    categories = ('stocks', 'bonds', 'cash', 'other', 'unknown')
    amounts = {key: Decimal(0) for key in categories}
    exposures = {row.security_id: row for row in db.query(InvestmentExposure).all()}
    rows = []
    excluded = 0
    for holding in holdings:
        if holding['value'] is None or holding['currency'] != 'USD' or holding['value'] < 0:
            excluded += 1
            continue
        value = Decimal(str(holding['value']))
        exposure = exposures.get(holding['security_id'])
        if exposure and holding['observed_at'] and exposure.as_of > date.fromisoformat(holding['observed_at'][:10]):
            exposure = None
        weights = {key: getattr(exposure, key) if exposure else Decimal(100 if key == 'unknown' else 0) for key in categories}
        for key in categories:
            amounts[key] += value * weights[key] / 100
        rows.append({'security_id': holding['security_id'], 'account_id': holding['account_id'],
                     'value': float(value), 'source': exposure.source if exposure else None,
                     'as_of': exposure.as_of.isoformat() if exposure else None,
                     'weights': {key: float(weights[key]) for key in categories}})
    total = sum(amounts.values())
    # Account balances and holdings can disagree or omit brokerage cash.
    # Expose coverage rather than filling the difference with an inferred asset.
    covered = bool(accounts and not excluded and all(
        a['value'] is not None and a['currency'] == 'USD' and
        abs(Decimal(str(a['value'])) - sum(Decimal(str(row['value'])) for row in rows if row['account_id'] == a['account_id'])) <= Decimal('0.01')
        for a in accounts))
    return {'amounts': {key: float(amounts[key]) for key in categories},
            'weights': {key: float(amounts[key] / total) if total else None for key in categories},
            'holdings': rows, 'excluded_holdings': excluded,
            'coverage': 'complete' if covered else 'partial', 'basis': 'observed_holdings'}


def remove_investment_data(db,item_id,account_ids):
    for model in (InvestmentHolding,InvestmentValuation,InvestmentActivityWindow):
        db.query(model).filter(model.account_id.in_(account_ids)).delete(synchronize_session=False)
    ids = select(InvestmentActivity.id).where(InvestmentActivity.item_id == item_id)
    db.query(InvestmentTransferDecision).filter(or_(InvestmentTransferDecision.outgoing_id.in_(ids),
                                                     InvestmentTransferDecision.incoming_id.in_(ids))).delete(synchronize_session=False)
    db.query(InvestmentActivityDecision).filter(InvestmentActivityDecision.activity_id.in_(ids)).delete(synchronize_session=False)
    db.query(InvestmentActivity).filter_by(item_id=item_id).delete(synchronize_session=False)
    db.query(InvestmentSyncState).filter_by(item_id=item_id).delete(synchronize_session=False)
