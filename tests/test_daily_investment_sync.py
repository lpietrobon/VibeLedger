from datetime import timedelta
from unittest.mock import patch

from app.api import routes
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import Account, Item, InvestmentValuation
from app.core.time import utcnow


def test_daily_selects_distinct_active_investment_items_and_isolates_failures(monkeypatch):
    monkeypatch.setattr(settings, 'investment_sync_enabled', True)
    with SessionLocal() as db:
        first = Item(plaid_item_id='daily-first', access_token_encrypted='unused', status='active')
        second = Item(plaid_item_id='daily-second', access_token_encrypted='unused', status='active')
        inactive = Item(plaid_item_id='daily-inactive', access_token_encrypted='unused', status='inactive')
        db.add_all([first, second, inactive]); db.flush()
        for index, item in enumerate([first, first, second, inactive]):
            db.add(Account(plaid_account_id=f'daily-{index}', item_id=item.id,
                           name='Investment', type='investment'))
        db.commit()
        calls = []
        def sync(_service, _db, item_id, start, end):
            calls.append((item_id, start, end))
            if item_id == first.id:
                raise RuntimeError('provider failed')
            now = utcnow()
            for account in _db.query(Account).filter_by(item_id=item_id):
                _db.add(InvestmentValuation(account_id=account.id, as_of_date=now.date(), observed_at=now,
                                            value=100, raw_json='{}', original_raw_json='{}'))
            _db.commit()
        with patch('app.services.investment_sync.InvestmentSyncService.sync_item', sync):
            result = routes.investments_daily_sync(db)
        assert [x[0] for x in calls] == [first.id, second.id]
        assert all(end - start == timedelta(days=29) for _, start, end in calls)
        assert result['status'] == 'error'
        assert [r['status'] for r in result['results']] == ['error', 'success']


def test_daily_does_not_collect_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, 'investment_sync_enabled', False)
    with SessionLocal() as db:
        assert routes.investments_daily_sync(db) == {'status': 'disabled', 'results': []}


def test_daily_reports_no_eligible_items(monkeypatch):
    monkeypatch.setattr(settings, 'investment_sync_enabled', True)
    with SessionLocal() as db:
        assert routes.investments_daily_sync(db) == {'status': 'no_items', 'results': []}


def test_daily_flags_missing_valuation(monkeypatch):
    monkeypatch.setattr(settings, 'investment_sync_enabled', True)
    with SessionLocal() as db:
        item = Item(plaid_item_id='daily-missing', access_token_encrypted='unused', status='active')
        db.add(item); db.flush()
        db.add(Account(plaid_account_id='daily-missing-account', item_id=item.id,
                       name='Investment', type='investment')); db.commit()
        with patch('app.services.investment_sync.InvestmentSyncService.sync_item', return_value={'status': 'success'}):
            result = routes.investments_daily_sync(db)
        assert result['status'] == 'error'
        assert result['results'][0]['status'] == 'incomplete'
        assert result['results'][0]['valued_accounts'] == 0


def test_old_same_day_valuation_does_not_count_as_a_new_observation(monkeypatch):
    monkeypatch.setattr(settings, 'investment_sync_enabled', True)
    with SessionLocal() as db:
        item = Item(plaid_item_id='daily-stale', access_token_encrypted='unused', status='active')
        db.add(item); db.flush()
        account = Account(plaid_account_id='daily-stale-account', item_id=item.id,
                          name='Investment', type='investment')
        db.add(account); db.flush()
        now = utcnow()
        db.add(InvestmentValuation(account_id=account.id, as_of_date=now.date(),
                                   observed_at=now-timedelta(minutes=1), value=100,
                                   raw_json='{}', original_raw_json='{}')); db.commit()
        with patch('app.services.investment_sync.InvestmentSyncService.sync_item', return_value={'status': 'success'}):
            result = routes.investments_daily_sync(db)
        assert result['status'] == 'error'
        assert result['results'][0]['status'] == 'incomplete'
