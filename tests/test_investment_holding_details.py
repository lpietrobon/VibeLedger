"""Readable holding metadata; unknown basis must not become zero."""
import pytest
from tests.test_investment_ingestion import Provider, seed, service, START, END
from app.db.session import SessionLocal
from app.services.investment_sync import investment_summary


@pytest.mark.parametrize('basis', [950.25, 0, None])
def test_holding_details_preserve_provider_metadata_and_basis(basis):
    provider = Provider()
    provider.holdings['securities'][0]['ticker_symbol'] = 'EXAMPLE'
    provider.holdings['holdings'][0]['cost_basis'] = basis
    with SessionLocal() as db:
        item = seed(db)
        assert service(provider).sync_item(db, item, START, END)['status'] == 'success'
        holding = investment_summary(db)['holdings'][0]
    assert holding['name'] == 'Fund'
    assert holding['ticker_symbol'] == 'EXAMPLE'
    assert holding['security_type'] == 'mutual fund'
    assert holding['cost_basis'] == basis


def test_missing_security_labels_remain_unknown():
    provider = Provider()
    provider.holdings['securities'] = [{'security_id': 'fund'}]
    with SessionLocal() as db:
        item = seed(db)
        assert service(provider).sync_item(db, item, START, END)['status'] == 'success'
        holding = investment_summary(db)['holdings'][0]
    assert holding['name'] is None
    assert holding['ticker_symbol'] is None
    assert holding['security_type'] is None
    assert holding['cost_basis'] is None
