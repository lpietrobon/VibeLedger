"""Allocation uses explicit exposure and never infers fund composition."""
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.models.models import Account, Item, InvestmentSecurity, InvestmentHolding, InvestmentValuation, InvestmentSyncState
from tests.conftest import AUTH_HEADERS


def seed():
    with SessionLocal() as db:
        item = Item(plaid_item_id='allocation-item', access_token_encrypted='unused', status='active')
        db.add(item); db.flush()
        account = Account(plaid_account_id='allocation-account', item_id=item.id, name='Broker', type='investment')
        db.add(account); db.flush()
        db.add(InvestmentSyncState(item_id=item.id, status='success', account_ids_json=f'[{account.id}]', last_success_at=datetime(2026, 1, 20)))
        db.add(InvestmentValuation(account_id=account.id, as_of_date=date(2026,1,20), observed_at=datetime(2026,1,20), value=120000, currency='USD', raw_json='{}', original_raw_json='{}'))
        for name, value in [('fund', 100000), ('cash', 20000)]:
            db.add(InvestmentSecurity(security_id=name, raw_json='{}'))
            db.flush()
            db.add(InvestmentHolding(account_id=account.id, security_id=name, value=value, currency='USD', raw_json='{}', is_current=True, observed_at=datetime(2026,1,20)))
        db.commit()
        return account.id


def test_weighted_allocation_and_unknown_exposure():
    seed()
    with TestClient(app) as client:
        def put(security, stocks, bonds, cash, other, unknown):
            return client.put('/investments/securities/' + security + '/exposure', headers=AUTH_HEADERS,
                              json={'stocks': stocks, 'bonds': bonds, 'cash': cash, 'other': other, 'unknown': unknown, 'source':'statement', 'as_of':'2026-01-01'})
        assert put('fund', 60, 40, 0, 0, 0).status_code == 200
        before = client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']
        assert before['amounts']['unknown'] == 20000
        assert put('cash', 0, 0, 100, 0, 0).status_code == 200
        result = client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']
        assert result['amounts'] == {'stocks': 60000, 'bonds': 40000, 'cash': 20000, 'other': 0, 'unknown': 0}
        assert result['weights']['stocks'] == pytest.approx(0.5)
        assert result['weights']['bonds'] == pytest.approx(1/3)
        assert result['weights']['cash'] == pytest.approx(1/6)
        assert len(result['holdings']) == 2
        assert put('fund', 60, 39, 0, 0, 0).status_code == 422
        assert client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']['amounts']['stocks'] == 60000


def test_partial_and_historical_coverage_does_not_invent_values():
    account_id = seed()
    with TestClient(app) as client:
        response = client.put('/investments/securities/fund/exposure', headers=AUTH_HEADERS,
            json={'stocks':100,'bonds':0,'cash':0,'other':0,'unknown':0,'source':'factsheet','as_of':'2026-02-01'})
        assert response.status_code == 200
        result = client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']
        assert result['amounts']['unknown'] == 120000
        with SessionLocal() as db:
            holding = db.query(InvestmentHolding).filter_by(security_id='cash', account_id=account_id).one()
            holding.value = None
            db.commit()
        result = client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']
        assert result['excluded_holdings'] == 1
        assert result['coverage'] == 'partial'
        assert result['amounts']['unknown'] == 100000


def test_invalid_allocation_does_not_mutate_existing():
    seed()
    with TestClient(app) as client:
        body = {'stocks':60,'bonds':40,'cash':0,'other':0,'unknown':0,'source':'source','as_of':'2026-01-01'}
        assert client.put('/investments/securities/fund/exposure', headers=AUTH_HEADERS, json=body).status_code == 200
        for changes in ({'stocks':-1}, {'stocks': 101}, {'source':'  '}, {'as_of':'invalid'}):
            assert client.put('/investments/securities/fund/exposure', headers=AUTH_HEADERS, json={**body, **changes}).status_code == 422
        assert client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']['amounts']['stocks'] == 60000


def test_account_coverage_does_not_cancel_offsets_between_accounts():
    first_id = seed()
    with SessionLocal() as db:
        first = db.get(Account, first_id)
        other = Account(plaid_account_id='allocation-other', item_id=first.item_id, name='Other', type='investment')
        db.add(other); db.flush()
        now = datetime(2026, 1, 20)
        db.add(InvestmentValuation(account_id=other.id, as_of_date=now.date(), observed_at=now,
                                   value=100, currency='USD', raw_json='{}', original_raw_json='{}'))
        db.add(InvestmentHolding(account_id=other.id, security_id='fund', value=200, currency='USD',
                                 raw_json='{}', is_current=True, observed_at=now))
        first_value = db.query(InvestmentValuation).filter_by(account_id=first_id).one()
        first_value.value = 119900
        db.commit()
    with TestClient(app) as client:
        result = client.get('/investments/summary', headers=AUTH_HEADERS).json()['allocation']
        assert result['coverage'] == 'partial'


def test_selection_limits_allocation_to_selected_account():
    account_id = seed()
    with SessionLocal() as db:
        first = db.get(Account, account_id)
        other = Account(plaid_account_id='other-brokerage', item_id=first.item_id, name='Other', type='investment')
        db.add(other); db.flush()
        now = datetime(2026, 1, 20)
        db.add(InvestmentValuation(account_id=other.id, as_of_date=now.date(), observed_at=now, value=300,
                                   currency='USD', raw_json='{}', original_raw_json='{}'))
        db.add(InvestmentHolding(account_id=other.id, security_id='fund', value=300, currency='USD',
                                 raw_json='{}', is_current=True, observed_at=now))
        db.commit()
        other_id = other.id
    with TestClient(app) as client:
        result = client.get('/investments/summary', params={'account_ids':other_id}, headers=AUTH_HEADERS).json()['allocation']
        assert result['amounts']['unknown'] == 300
        assert all(row['account_id'] == other_id for row in result['holdings'])
