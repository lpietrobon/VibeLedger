"""Investment activity is an inspectable provider feed, isolated from spending."""
import json
from datetime import date

from fastapi.testclient import TestClient
from app.db.session import SessionLocal
from app.main import app
from app.models.models import Account, InvestmentActivity, InvestmentSecurity
from tests.conftest import AUTH_HEADERS
from tests.test_investment_contributions import seed, event


def test_trade_details_filters_and_pagination():
    item, (one, two) = seed(((1000, 1100), (1000, 1000)))
    event(item, one, 'buy order', date(2026, 1, 10), 102, 'buy', 'buy')
    event(item, one, 'sell order', date(2026, 1, 12), -80, 'sell', 'sell')
    event(item, one, 'dividend', date(2026, 1, 15), -5, 'cash', 'dividend')
    event(item, two, 'other account', date(2026, 1, 11), 20, 'buy', 'buy')
    with SessionLocal() as db:
        db.add(InvestmentSecurity(security_id='stock', raw_json=json.dumps({'name':'Example Fund', 'ticker_symbol':'TEST'})))
        row = db.query(InvestmentActivity).filter_by(provider_id='buy order').one()
        row.security_id='stock'
        row.raw_json=json.dumps({'name':'buy order', 'type':'buy', 'subtype':'buy', 'iso_currency_code':'USD',
                                 'quantity':2, 'price':50, 'fees':2})
        db.get(Account, two).subtype = 'roth'
        db.commit()
    with TestClient(app) as client:
        params={'account_ids':one, 'trades_only':'true', 'limit':1, 'offset':1}
        response=client.get('/investments/activity',params=params,headers=AUTH_HEADERS)
        assert response.status_code==200, response.text
        body=response.json(); row=body['items'][0]
        assert body['total']==2 and body['has_more'] is False and body['history_verified'] is False
        assert (row['account_name'],row['date'],row['type'],row['security_name'],row['ticker_symbol']) == ('Investment 0','2026-01-10','buy','Example Fund','TEST')
        assert (row['quantity'],row['price'],row['fees'],row['amount'],row['currency']) == (2,50,2,102,'USD')
        roth=client.get('/investments/activity',params={'tax_filter':'roth'},headers=AUTH_HEADERS).json()
        assert [r['name'] for r in roth['items']]==['other account']
        dated=client.get('/investments/activity',params={'start_date':'2026-01-12','end_date':'2026-01-15'},headers=AUTH_HEADERS).json()
        assert [r['name'] for r in dated['items']]==['dividend','sell order']
        assert client.get('/investments/activity',params={'start_date':'2026-01-12'},headers=AUTH_HEADERS).status_code==422


def test_removed_records_are_not_displayed_and_missing_details_stay_missing():
    item, (one,) = seed()
    event(item, one, 'gone', date(2026, 1, 10), 10, 'buy', 'buy')
    event(item, one, 'unnamed', date(2026, 1, 11), -10, 'sell', 'sell')
    with SessionLocal() as db:
        db.query(InvestmentActivity).filter_by(provider_id='gone').one().is_removed=True
        db.commit()
    with TestClient(app) as client:
        body=client.get('/investments/activity',headers=AUTH_HEADERS).json()
    assert body['total']==1 and body['items'][0]['name']=='unnamed'
    assert body['items'][0]['quantity'] is None and body['items'][0]['ticker_symbol'] is None


def test_provider_trade_ingestion_is_visible_without_touching_spending():
    from tests.test_investment_ingestion import Provider, START, END, seed as provider_seed, service
    from app.models.models import Transaction
    provider=Provider()
    provider.activity['investment_transactions'][0].update(price=120, fees=1.25)
    provider.holdings['securities'][0]['ticker_symbol']='TEST'
    with SessionLocal() as db:
        item=provider_seed(db)
        service(provider).sync_item(db,item,START,END)
        spending_before=[(t.plaid_transaction_id,t.amount) for t in db.query(Transaction).all()]
    with TestClient(app) as client:
        response=client.get('/investments/activity',params={'trades_only':True},headers=AUTH_HEADERS)
    assert response.status_code==200
    body=response.json(); row=body['items'][0]
    assert (row['name'],row['ticker_symbol'],row['quantity'],row['price'],row['fees']) == ('Fund buy','TEST',10,120,1.25)
    assert body['coverage'][0]['requested_start_date']==str(START)
    assert body['coverage'][0]['requested_end_date']==str(END)
    with SessionLocal() as db:
        assert [(t.plaid_transaction_id,t.amount) for t in db.query(Transaction).all()] == spending_before
