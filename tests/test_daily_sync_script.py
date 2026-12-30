from unittest.mock import Mock
import scripts.daily_sync as daily


def test_investment_failure_makes_daily_job_fail(monkeypatch):
    monkeypatch.setenv('VIBELEDGER_API_TOKEN', 'test')
    bank = Mock(); bank.json.return_value = {'results': [{'status': 'success'}]}
    investments = Mock(); investments.json.return_value = {'status': 'error', 'results': []}
    post = Mock(side_effect=[bank, investments]); monkeypatch.setattr(daily.httpx, 'post', post)
    assert daily.main() == 1
    assert post.call_count == 2


def test_disabled_collector_is_not_reported_as_success(monkeypatch):
    monkeypatch.setenv('VIBELEDGER_API_TOKEN', 'test')
    bank = Mock(); bank.json.return_value = {'results': []}
    investments = Mock(); investments.json.return_value = {'status': 'disabled', 'results': []}
    monkeypatch.setattr(daily.httpx, 'post', Mock(side_effect=[bank, investments]))
    assert daily.main() == 1


def test_investments_still_run_when_transaction_request_fails(monkeypatch):
    import httpx
    monkeypatch.setenv('VIBELEDGER_API_TOKEN', 'test')
    investment = Mock(); investment.json.return_value = {'status': 'success', 'results': []}
    post = Mock(side_effect=[httpx.ConnectError('unavailable'), investment])
    monkeypatch.setattr(daily.httpx, 'post', post)
    assert daily.main() == 1
    assert post.call_count == 2
