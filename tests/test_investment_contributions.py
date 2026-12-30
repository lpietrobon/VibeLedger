"""Literal flow contracts using synthetic provider records only."""
import json
from datetime import date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.db.session import SessionLocal
from app.main import app
from app.models.models import Account, Item, InvestmentActivity, InvestmentSyncState, InvestmentValuation
from tests.conftest import AUTH_HEADERS

START, END = date(2026, 1, 1), date(2026, 1, 31)


def seed(values=((1000, 1250),)):
    with SessionLocal() as db:
        item = Item(plaid_item_id='flows', access_token_encrypted='unused', status='active')
        db.add(item); db.flush(); ids = []
        for i, (opening, closing) in enumerate(values):
            a = Account(plaid_account_id=f'flows-{i}', item_id=item.id, name=f'Investment {i}',
                        type='investment', subtype='brokerage', currency='USD')
            db.add(a); db.flush(); ids.append(a.id)
            for day, amount in ((START, opening), (END, closing)):
                db.add(InvestmentValuation(account_id=a.id, as_of_date=day,
                    observed_at=datetime.combine(day, datetime.min.time()), value=amount, currency='USD',
                    raw_json='{}', original_raw_json='{}'))
        db.add(InvestmentSyncState(item_id=item.id, status='success', last_success_at=datetime(2026,1,31),
            window_start=START, window_end=END, account_ids_json=json.dumps(ids)))
        db.commit(); return item.id, ids


def event(item, account, key, day, amount, kind, subtype, currency='USD', **extra):
    raw = {'name':key, 'type':kind, 'subtype':subtype, 'iso_currency_code':currency, **extra}
    with SessionLocal() as db:
        db.add(InvestmentActivity(provider_id=key, item_id=item, account_id=account, date=day,
            amount=Decimal(str(amount)), type=kind, raw_json=json.dumps(raw),
            original_raw_json=json.dumps(raw), revision=1, is_removed=False)); db.commit()


def report(client, ids=None):
    params = {'start_date':str(START), 'end_date':str(END)}
    if ids is not None: params['account_ids'] = ids
    response = client.get('/investments/performance', params=params, headers=AUTH_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def send(client, path, revision, payload):
    return client.post(path, headers={**AUTH_HEADERS,'X-Ledger-Revision':str(revision)}, json=payload)


def test_deposit_trade_and_dividend_are_counted_once_with_clear_uncertainty():
    item, (account,) = seed()
    event(item, account, 'deposit', date(2026,1,15), -200, 'cash', 'contribution')
    event(item, account, 'buy', date(2026,1,18), 60, 'buy', 'buy')
    event(item, account, 'dividend', date(2026,1,19), -5, 'cash', 'dividend')
    with TestClient(app) as client: result = report(client)
    assert result['status'] == 'estimated' and result['history_verified'] is False
    assert (result['opening_value'],result['closing_value'],result['deposits'],result['withdrawals'],result['gain']) == (1000,1250,200,0,50)
    assert {row['name']:row['classification'] for row in result['activity']} == {'deposit':'deposit','buy':'internal','dividend':'internal'}


def test_positive_buy_contribution_and_withdrawal_use_plaid_signs():
    item, (account,) = seed(((1000,1150),))
    event(item,account,'contribution buy',date(2026,1,10),200,'buy','contribution')
    event(item,account,'withdrawal',date(2026,1,20),100,'cash','withdrawal')
    with TestClient(app) as client: result=report(client)
    assert (result['deposits'],result['withdrawals'],result['net_contributions'],result['gain']) == (200,100,100,50)


def test_missing_history_unknown_currency_and_observation_boundary_do_not_fake_gain():
    item,(account,)=seed(); event(item,account,'on opening',START,-200,'cash','deposit')
    with TestClient(app) as client:
        result=report(client); assert result['status']=='partial' and result['deposits']==200 and result['gain'] is None
        with SessionLocal() as db:
            state=db.get(InvestmentSyncState,item); state.window_start=date(2026,1,20); db.commit()
        result=report(client); assert result['status']=='unavailable' and result['deposits'] is None
        with SessionLocal() as db:
            state=db.get(InvestmentSyncState,item); state.window_start=START
            db.get(Account,account).currency='EUR'; db.commit()
        result=report(client); assert result['status']=='unavailable' and result['gain'] is None


def test_single_snapshot_still_allows_reported_flows_but_not_gain():
    item,(account,)=seed(); event(item,account,'deposit',date(2026,1,15),-200,'cash','deposit')
    with SessionLocal() as db:
        db.query(InvestmentValuation).filter_by(account_id=account,as_of_date=END).delete(); db.commit()
    with TestClient(app) as client: result=report(client)
    assert result['status']=='partial' and result['deposits']==200 and result['gain'] is None
    assert result['flow_start_date']==str(START) and result['flow_end_date']==str(END)


def test_gain_and_activity_dates_remain_distinct():
    item,(account,)=seed(); event(item,account,'early',date(2026,1,3),-100,'cash','deposit'); event(item,account,'later',date(2026,1,15),-200,'cash','deposit')
    with SessionLocal() as db:
        row=db.query(InvestmentValuation).filter_by(account_id=account,as_of_date=START).one()
        row.as_of_date=date(2026,1,5); row.observed_at=datetime(2026,1,5); db.commit()
    with TestClient(app) as client: result=report(client)
    assert (result['deposits'],result['gain_net_contributions'],result['gain']) == (300,200,50)
    assert result['flow_start_date']==str(START) and result['start_date']=='2026-01-05'


def test_potential_internal_transfer_can_be_confirmed_and_undone():
    item,(first,second)=seed(((1000,900),(1000,1100)))
    event(item,first,'out',date(2026,1,10),100,'cash','withdrawal'); event(item,second,'in',date(2026,1,11),-100,'cash','deposit')
    with TestClient(app) as client:
        initial=report(client); pair=initial['transfer_suggestions'][0]; assert initial['gain'] is None
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200, saved.text
        pooled=report(client); assert pooled['status']=='estimated' and pooled['deposits']==pooled['withdrawals']==pooled['gain']==0
        single=report(client,[first]); assert single['withdrawals']==100 and single['gain']==0
        undone=client.delete(f"/investments/transfer-decisions/{saved.json()['id']}",headers={**AUTH_HEADERS,'X-Ledger-Revision':str(single['revision'])})
        assert undone.status_code==200 and report(client)['status']=='needs_review'


def test_separate_movements_and_amount_difference():
    item,(first,second)=seed(((1000,900),(1000,1099)))
    event(item,first,'out',date(2026,1,10),100,'cash','withdrawal'); event(item,second,'in',date(2026,1,11),-99,'cash','deposit')
    with TestClient(app) as client:
        initial=report(client); pair=initial['transfer_suggestions'][0]
        assert (pair['outgoing_amount'],pair['incoming_amount'])==(100,99)
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        result=report(client); assert result['deposits']==result['withdrawals']==0 and result['gain']==-1


def test_stale_decisions_are_not_reused_after_source_correction():
    item,(first,second)=seed(((1000,900),(1000,1100)))
    event(item,first,'out',date(2026,1,10),100,'cash','withdrawal'); event(item,second,'in',date(2026,1,11),-100,'cash','deposit')
    with TestClient(app) as client:
        initial=report(client); pair=initial['transfer_suggestions'][0]
        with SessionLocal() as db:
            row=db.get(InvestmentActivity,pair['incoming_id']); row.amount=-99; row.revision+=1; db.commit()
        stale=send(client,'/investments/transfer-decisions',initial['revision'],{'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert stale.status_code==409
        fresh=report(client); saved=send(client,'/investments/transfer-decisions',fresh['revision'],{'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        with SessionLocal() as db:
            row=db.get(InvestmentActivity,pair['incoming_id']); row.amount=-98; row.revision+=1; db.commit()
        changed=report(client); assert changed['status']=='needs_review' and changed['gain'] is None
        assert any('changed' in x.lower() for x in changed['reasons'])


def test_unknown_activity_can_be_reviewed_using_its_reported_record():
    item,(account,)=seed(); event(item,account,'unclear',date(2026,1,15),-200,'transfer','transfer')
    with TestClient(app) as client:
        initial=report(client); row=initial['activity'][0]; assert initial['gain'] is None
        saved=send(client,'/investments/activity-decisions',initial['revision'],{'activity_id':row['id'],'classification':'deposit'})
        assert saved.status_code==200, saved.text
        result=report(client); assert result['deposits']==200 and result['gain']==50
        undone=client.delete(f"/investments/activity-decisions/{saved.json()['id']}",headers={**AUTH_HEADERS,'X-Ledger-Revision':str(result['revision'])})
        assert undone.status_code==200 and report(client)['gain'] is None


def test_pending_or_missing_currency_cannot_be_manually_guessed():
    item,(account,)=seed(); event(item,account,'pending',date(2026,1,15),-200,'transfer','transfer',pending=True)
    with TestClient(app) as client:
        result=report(client); row=result['activity'][0]
        response=send(client,'/investments/activity-decisions',result['revision'],{'activity_id':row['id'],'classification':'deposit'})
        assert response.status_code==422 and result['gain'] is None


def test_confirmed_transfer_crossing_gain_snapshots_never_becomes_gain():
    item,(first,second)=seed(((1000,900),(1000,1100)))
    event(item,first,'out',date(2026,1,3),100,'cash','withdrawal'); event(item,second,'in',date(2026,1,7),-100,'cash','deposit')
    with SessionLocal() as db:
        for account in (first,second):
            row=db.query(InvestmentValuation).filter_by(account_id=account,as_of_date=START).one()
            row.as_of_date=date(2026,1,5); row.observed_at=datetime(2026,1,5)
            if account==first: row.value=900
        db.commit()
    with TestClient(app) as client:
        initial=report(client); pair=initial['transfer_suggestions'][0]
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        result=report(client); assert result['status']=='partial' and result['net_contributions']==0 and result['gain'] is None
        assert any('transit' in x.lower() for x in result['reasons'])


def test_investment_changes_advance_ledger_revision():
    from app.models.models import InvestmentHolding, InvestmentSecurity
    item,(account,)=seed()
    with TestClient(app):
        with SessionLocal() as db:
            db.add(InvestmentSecurity(security_id='security',raw_json='{}')); db.commit()
            row=InvestmentHolding(account_id=account,security_id='security',value=10,currency='USD',raw_json='{}',is_current=True,observed_at=datetime(2026,1,31))
            db.add(row); db.commit(); before=db.scalar(text('SELECT version FROM ledger_revision WHERE id=1'))
            row.value=20; db.commit(); after=db.scalar(text('SELECT version FROM ledger_revision WHERE id=1'))
    assert after>before
