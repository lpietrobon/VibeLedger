"""Synthetic sync boundaries. No institution or bank credentials required."""
from datetime import date, timedelta

from app.models.models import SyncState
from app.services.security import encrypt_token
from app.services.sync_service import SyncService
from tests.test_spending_integrity import book


class Feed:
    def __init__(self):
        self.amounts = {"bank": 500, "card": 100}
        self.rows = []
        self.complete = True

    def get_accounts(self, token):
        return [dict(account_id=k, name=k, type="credit" if k == "card" else "depository",
                     subtype="credit card" if k == "card" else "checking", current_balance=v,
                     iso_currency_code="USD", available_balance=12345) for k, v in self.amounts.items()]

    def sync_transactions(self, token, cursor):
        return {"added": self.rows, "next_cursor": "next",
                "history_complete": self.complete}

    def get_historical_transactions(self, *args):
        return []


def start(b):
    b.item.access_token_encrypted = encrypt_token("test")
    b.db.delete(b.accounts["other"])
    b.db.commit()
    feed = Feed()
    service = SyncService(feed)
    def sync():
        service.sync_item(b.db, b.item.id)
        return report(b)
    assert all(r["status"] == "unknown" for r in sync().values())
    return feed, sync


def report(b):
    data = b.get("/analytics/data-health")
    return {r["account"]: r for r in data["balance_checks"]}


def row(k, account, amount, **kwargs):
    return dict(transaction_id=k, account_id=account, name=k, amount=amount,
                date=date.today().isoformat(), **kwargs)


def test_same_day_transfer_purchase_and_pending_preserve_account_signs():
    with book() as b:
        feed, sync = start(b)
        feed.rows = [row("payment", "bank", 30), row("payment-in", "card", -30),
                     row("coffee", "card", 4.25), row("pending", "bank", 200, pending=True)]
        feed.amounts = {"bank": 470, "card": 74.25}
        checks = sync()
        assert checks["bank"]["posted_change"] == -30
        assert checks["card"]["posted_change"] == -25.75
        assert all(r["status"] == "consistent" and r["difference"] == 0 for r in checks.values())
        feed.rows = []
        feed.amounts["bank"] = 469.99
        assert sync()["bank"]["difference"] == -0.01
        assert sync()["bank"]["status"] == "review"
        assert sync()["card"]["status"] == "consistent"
        feed.rows = [row("fee", "bank", .01)]
        assert sync()["bank"]["difference"] == 0


def test_inadequate_evidence_never_uses_available_balance_or_mixed_currency():
    with book() as b:
        feed, sync = start(b)
        feed.amounts["card"] = None
        feed.rows = [row("foreign", "bank", 5, iso_currency_code="EUR")]
        assert all(r["status"] == "unknown" for r in sync().values())
        feed.complete = False
        feed.amounts["card"] = 95
        assert sync()["card"]["status"] == "unknown"


def test_backfill_failure_and_stale_data_cannot_report_success():
    with book() as b:
        feed, sync = start(b)
        assert sync()["bank"]["status"] == "consistent"
        state = b.db.get(SyncState, b.item.id)
        state.last_success_at -= timedelta(days=3)
        b.db.commit()
        assert report(b)["bank"]["status"] == "unknown"
        sync()
        SyncService(feed).sync_item_historical(b.db, b.item.id, date.today(), date.today())
        assert report(b)["bank"]["status"] == "unknown"
        assert sync()["bank"]["status"] == "unknown"
        assert sync()["bank"]["status"] == "consistent"
        state.last_error_code = "sync_failed"
        b.db.commit()
        assert report(b)["bank"]["status"] == "unknown"
