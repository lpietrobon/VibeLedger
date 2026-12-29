"""INV-07 frozen RED contract for M3 investment visibility (synthetic only)."""
from datetime import datetime
from tests.test_investment_ingestion import Provider, seed, service, START, END
from app.db.session import SessionLocal
from app.services.investment_sync import investment_summary


def test_summary_exposes_filtered_holdings_history_and_qualifications(monkeypatch):
    monkeypatch.setattr("app.services.investment_sync.utcnow", lambda: datetime(2026, 1, 20))
    with SessionLocal() as db:
        item_id = seed(db)
        service(Provider()).sync_item(db, item_id, START, END)
        result = investment_summary(db, start_date=START, end_date=END, account_ids=None, tax_filter="all")
    assert result["currency"] == "USD"
    assert result["as_of"]["provenance"] == "observed"
    assert result["effective_range"] == {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    assert result["total_value"] == 1250
    assert result["holdings"][0]["security_id"] == "fund"
    assert result["history"][0]["value"] == 1250
    assert result["gain"] is None


def test_empty_or_missing_data_is_absent_not_zero():
    with SessionLocal() as db:
        result = investment_summary(db, start_date=START, end_date=END, account_ids=None, tax_filter="all")
    assert result["total_value"] is None
    assert result["state"] == "not_connected"


def test_endpoint_accepts_exact_bounds_and_account_scope():
    from fastapi.testclient import TestClient
    from app.main import app
    from tests.conftest import AUTH_HEADERS
    with TestClient(app) as client:
        response = client.get("/investments/summary", params={"start_date":"2026-01-01", "end_date":"2026-01-31", "tax_filter":"roth", "account_ids": 999}, headers=AUTH_HEADERS)
    assert response.status_code == 200
    assert response.json()["effective_range"] == {"start_date":"2026-01-01", "end_date":"2026-01-31"}


def test_historical_summary_never_uses_later_values_or_holdings(monkeypatch):
    with SessionLocal() as db:
        item_id = seed(db)
        provider = Provider()
        collector = service(provider)
        monkeypatch.setattr("app.services.investment_sync.utcnow", lambda: datetime(2026, 1, 20))
        collector.sync_item(db, item_id, START, END)
        monkeypatch.setattr("app.services.investment_sync.utcnow", lambda: datetime(2026, 2, 5))
        provider.holdings["accounts"][0]["balances"]["current"] = 2000
        provider.holdings["holdings"][0]["institution_value"] = 1950
        collector.sync_item(db, item_id, START, END)

        historical = investment_summary(db, start_date=START, end_date=END)
        missing = investment_summary(db, end_date=datetime(2025, 12, 31).date())
        latest = investment_summary(db)

    assert historical["total_value"] == historical["accounts"][0]["value"] == 1250
    assert historical["as_of"]["observed_at"].startswith("2026-01-20")
    assert historical["snapshot_end_date"] == "2026-01-20"
    assert [row["value"] for row in historical["history"]] == [1250]
    assert historical["holdings"] == []
    assert missing["state"] == "empty"
    assert missing["total_value"] is None
    assert missing["history"] == []
    assert latest["total_value"] == 2000
    assert latest["holdings"][0]["value"] == 1950


def test_taxable_filter_excludes_unknown_tax_treatment():
    from app.models.models import Account, Item
    with SessionLocal() as db:
        item = Item(plaid_item_id='tax-scope-item', access_token_encrypted='unused', status='active')
        db.add(item)
        db.flush()
        for subtype in (None, 'other', 'brokerage', 'roth'):
            db.add(Account(plaid_account_id=f'tax-scope-{subtype}', item_id=item.id,
                           name=str(subtype), type='investment', subtype=subtype))
        db.commit()
        taxable = investment_summary(db, tax_filter='taxable')
        all_accounts = investment_summary(db, tax_filter='all')
    assert [account['subtype'] for account in taxable['accounts']] == ['brokerage']
    assert len(all_accounts['accounts']) == 4
