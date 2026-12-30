"""Cases that must fail closed when Plaid activity is ambiguous or revised."""
from datetime import date
from fastapi.testclient import TestClient
from app.db.session import SessionLocal
from app.main import app
from app.models.models import InvestmentActivity
from tests.conftest import AUTH_HEADERS
from tests.test_investment_contributions import seed, event, report, send


def test_negative_contribution_purchase_is_reviewed_not_silently_treated_as_trade():
    item,(account,)=seed()
    event(item,account,'wrong sign',date(2026,1,15),-200,'buy','contribution')
    with TestClient(app) as client:
        result=report(client)
    assert result['status']=='needs_review' and result['gain'] is None
    assert result['activity'][0]['classification']=='review'


def test_generic_transfer_confirmation_works_for_selected_and_pooled_accounts():
    item,(one,two)=seed(((1000,900),(1000,1100)))
    event(item,one,'out',date(2026,1,10),100,'transfer','transfer')
    event(item,two,'in',date(2026,1,11),-100,'transfer','transfer')
    with TestClient(app) as client:
        initial=report(client); assert initial['status']=='needs_review'
        pair=initial['transfer_suggestions'][0]
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{
            'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        pooled=report(client); assert pooled['status']=='estimated' and pooled['gain']==0
        one_result=report(client,[one]); assert one_result['withdrawals']==100 and one_result['gain']==0


def test_cash_and_contribution_purchase_duplicate_stays_open_after_pairing():
    item,(one,two)=seed(((1000,900),(1000,1100)))
    event(item,one,'out',date(2026,1,10),100,'cash','withdrawal')
    event(item,two,'cash in',date(2026,1,11),-100,'cash','contribution')
    event(item,two,'contribution purchase',date(2026,1,11),100,'buy','contribution')
    with TestClient(app) as client:
        initial=report(client)
        pair=next(p for p in initial['transfer_suggestions'] if p['incoming_amount']==100 and p['incoming_id']!=p['outgoing_id'])
        with SessionLocal() as db:
            incoming=db.get(InvestmentActivity,pair['incoming_id'])
            if incoming.type!='cash':
                pair=next(p for p in initial['transfer_suggestions'] if db.get(InvestmentActivity,p['incoming_id']).type=='cash')
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{
            'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        result=report(client)
        assert result['status']=='needs_review' and result['gain'] is None
        assert any('same contribution' in reason for reason in result['reasons'])
        buy=next(r for r in result['activity'] if r['name']=='contribution purchase')
        saved=send(client,'/investments/activity-decisions',result['revision'],{'activity_id':buy['id'],'classification':'internal'})
        assert saved.status_code==200
        assert report(client)['gain']==0


def test_decisions_require_revision_and_stale_activity_decision_is_not_reused():
    item,(account,)=seed()
    event(item,account,'unclear',date(2026,1,15),-200,'transfer','transfer')
    with TestClient(app) as client:
        initial=report(client); row=initial['activity'][0]
        payload={'activity_id':row['id'],'classification':'deposit'}
        assert client.post('/investments/activity-decisions',headers=AUTH_HEADERS,json=payload).status_code==422
        saved=send(client,'/investments/activity-decisions',initial['revision'],payload)
        assert saved.status_code==200
        with SessionLocal() as db:
            activity=db.get(InvestmentActivity,row['id']); activity.amount=-190; activity.revision+=1; db.commit()
        after=report(client); assert after['status']=='needs_review' and after['gain'] is None
        assert after['activity'][0]['decision_stale']


def test_in_kind_transfer_does_not_assume_the_reported_amount_is_cash_value():
    from app.models.models import InvestmentSecurity
    item,(account,)=seed()
    event(item,account,'shares transferred',date(2026,1,15),-200,'transfer','transfer')
    with SessionLocal() as db:
        db.add(InvestmentSecurity(security_id='shares',raw_json='{}'))
        db.query(InvestmentActivity).filter_by(provider_id='shares transferred').one().security_id='shares'
        db.commit()
    with TestClient(app) as client:
        result=report(client); row=result['activity'][0]
        assert result['status']=='needs_review' and result['gain'] is None
        assert 'deposit' not in row['allowed_classifications']
        response=send(client,'/investments/activity-decisions',result['revision'],{'activity_id':row['id'],'classification':'deposit'})
        assert response.status_code==422


def test_a_previously_reported_omitted_event_does_not_silently_disappear_from_gain():
    item,(account,)=seed()
    event(item,account,'vanished',date(2026,1,15),-200,'cash','deposit')
    with SessionLocal() as db:
        row=db.query(InvestmentActivity).one(); row.is_removed=True; row.revision+=1; db.commit()
    with TestClient(app) as client:
        result=report(client)
        assert result['status']=='needs_review' and result['gain'] is None and result['deposits'] is None
        assert result['activity'][0]['classification']=='no longer reported'
        with SessionLocal() as db:
            row=db.query(InvestmentActivity).one(); row.is_removed=False; row.revision+=1; db.commit()
        assert report(client)['gain']==50


def test_transfer_on_observation_date_withholds_gain_even_if_both_legs_are_paired():
    item,(one,two)=seed(((1000,900),(1000,1100)))
    event(item,one,'out on boundary',date(2026,1,1),100,'cash','withdrawal')
    event(item,two,'in on boundary',date(2026,1,1),-100,'cash','deposit')
    with TestClient(app) as client:
        initial=report(client); pair=initial['transfer_suggestions'][0]
        saved=send(client,'/investments/transfer-decisions',initial['revision'],{
            'outgoing_id':pair['outgoing_id'],'incoming_id':pair['incoming_id'],'decision':'same_transfer'})
        assert saved.status_code==200
        result=report(client); assert result['status']=='partial' and result['gain'] is None
        assert any('observation' in reason for reason in result['reasons'])
