from unittest.mock import patch
from datetime import timedelta
from fastapi.testclient import TestClient
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.models import Account, InvestmentActivity, InvestmentActivityWindow
from tests.conftest import AUTH_HEADERS
from tests.test_investment_ingestion import Provider, START, END, seed, service


def test_incomplete_history_backfill_does_not_delete_previously_seen_activity():
    with SessionLocal() as db:
        item=seed(db); provider=Provider(); collector=service(provider)
        collector.sync_item(db,item,START,END)
        provider.activity['investment_transactions']=[]
        collector.sync_item(db,item,START,END,reconcile_missing=False)
        assert not db.query(InvestmentActivity).one().is_removed
        assert db.query(InvestmentActivityWindow).count()==1


def test_backfill_uses_selected_items_and_730_day_window(monkeypatch):
    monkeypatch.setattr(settings,'investment_sync_enabled',True)
    with SessionLocal() as db:
        item=seed(db); provider=Provider(); service(provider).sync_item(db,item,START,END)
        account=db.query(Account).filter_by(plaid_account_id='broker').one().id
    calls=[]
    def sync(_service,_db,item_id,start,end,*,reconcile_missing=True):
        calls.append((item_id,start,end,reconcile_missing))
    with TestClient(app) as client, patch('app.services.investment_sync.InvestmentSyncService.sync_item',sync):
        result=client.post('/investments/history',params={'account_ids':account},headers=AUTH_HEADERS)
    assert result.status_code==200 and result.json()['status']=='success'
    assert calls[0][0]==item and calls[0][2]-calls[0][1]==timedelta(days=729) and calls[0][3] is False


def test_backfill_remains_disabled_behind_the_existing_feature_flag(monkeypatch):
    monkeypatch.setattr(settings,'investment_sync_enabled',False)
    with TestClient(app) as client:
        assert client.post('/investments/history',headers=AUTH_HEADERS).status_code==409


def test_backfill_rolls_back_a_failed_item_before_processing_the_next(monkeypatch):
    from app.models.models import Item
    monkeypatch.setattr(settings,'investment_sync_enabled',True)
    with SessionLocal() as db:
        first=seed(db)
        db.add(Account(plaid_account_id='first-broker',item_id=first,name='First',type='investment'))
        second=Item(plaid_item_id='second-item',access_token_encrypted='unused',status='active')
        db.add(second); db.flush()
        db.add(Account(plaid_account_id='second-broker',item_id=second.id,name='Second',type='investment'))
        db.commit()
    def sync(_service,db,item_id,start,end,*,reconcile_missing=True):
        if item_id==first:
            db.add(Account(plaid_account_id='must-roll-back',item_id=item_id,name='Temporary',type='investment'))
            raise RuntimeError('partial failure')
        db.commit()
    with TestClient(app) as client, patch('app.services.investment_sync.InvestmentSyncService.sync_item',sync):
        response=client.post('/investments/history',headers=AUTH_HEADERS)
    assert response.status_code==200 and response.json()['status']=='error'
    assert [r['status'] for r in response.json()['results']]==['error','success']
    with SessionLocal() as db:
        assert db.query(Account).filter_by(plaid_account_id='must-roll-back').count()==0
