"""Literal portfolio accounting examples, independent of provider event labels."""
from datetime import date
from decimal import Decimal
from app.services.investment_performance import Flow, account_performance


def flow(account, amount, direction, counterpart=None):
    return Flow(account_id=account, date=date(2026, 1, 15), value=Decimal(amount), direction=direction, counterpart_account_id=counterpart, pair_id='pair' if counterpart else None)


def test_external_deposit_and_withdrawal_examples():
    deposit = account_performance(Decimal('1000'), Decimal('1250'), [flow(1, '200', 'in')], {1})
    assert deposit['deposits'] == Decimal('200')
    assert deposit['withdrawals'] == 0
    assert deposit['capital'] == Decimal('1200')
    assert deposit['gain'] == Decimal('50')
    withdrawal = account_performance(Decimal('1000'), Decimal('950'), [flow(1, '100', 'out')], {1})
    assert withdrawal['withdrawals'] == Decimal('100')
    assert withdrawal['capital'] == Decimal('900')
    assert withdrawal['gain'] == Decimal('50')


def test_transfer_boundary_uses_actual_selected_accounts():
    flows = [flow(1, '100', 'out', 2), flow(2, '100', 'in', 1)]
    portfolio = account_performance(Decimal('1000'), Decimal('1050'), flows, {1, 2})
    assert portfolio['deposits'] == portfolio['withdrawals'] == 0
    assert portfolio['gain'] == Decimal('50')
    account = account_performance(Decimal('1000'), Decimal('950'), flows, {1})
    assert account['withdrawals'] == Decimal('100')
    assert account['gain'] == Decimal('50')


def test_unpaired_or_mismatched_transfers_are_rejected():
    import pytest
    from dataclasses import replace
    leg = flow(1, '100', 'out', 2)
    matching = flow(2, '100', 'in', 1)
    for events in ([leg], [leg, replace(matching, value=Decimal('99'))],
                   [leg, replace(matching, direction='out')],
                   [leg, replace(matching, pair_id='another')]):
        with pytest.raises(ValueError, match='transfer'):
            account_performance(Decimal('1000'), Decimal('1000'), events, {1, 2})
