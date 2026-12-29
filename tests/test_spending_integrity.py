"""Synthetic USD accounting regression fixtures."""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import routes
from app.db.base import Base
from app.db.schema_patches import apply_patches
from app.models.models import Account, Item, Transaction, TransferPair
from app.services import transfer_detector as transfers
from app.services.duplicate_corrections import create_correction
from app.services.refund_detector import classify_refunds

CARD = "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"


class Book:
    def __init__(self, db, client):
        self.db, self.client = db, client
        self.item = Item(plaid_item_id="fixture", access_token_encrypted="unused",
                         status="active", institution_name="Test Bank")
        db.add(self.item)
        db.flush()
        self.accounts = {}
        for name, kind, subtype in [("bank", "depository", "checking"),
                                    ("other", "depository", "savings"),
                                    ("card", "credit", "credit card")]:
            self.accounts[name] = Account(plaid_account_id=name, item_id=self.item.id,
                                          name=name, type=kind, subtype=subtype, currency="USD")
        db.add_all(self.accounts.values())
        db.commit()

    def add(self, key, account, amount, day, detail=None, code=None, name=None):
        raw = {"iso_currency_code": "USD"}
        if detail:
            raw["personal_finance_category"] = {"detailed": detail}
        if code:
            raw["transaction_code"] = code
        t = Transaction(plaid_transaction_id=key, account_id=self.accounts[account].id,
                        item_id=self.item.id, date=date.fromisoformat("2026-" + day),
                        amount=Decimal(str(amount)), name=name or key, pending=False,
                        raw_json=json.dumps(raw))
        self.db.add(t)
        self.db.flush()
        return t

    def refresh(self):
        from app.services.sync_service import finalize_import
        finalize_import(self.db)
        self.db.commit()

    def get(self, path, **params):
        r = self.client.get(path, params=params)
        assert r.status_code == 200, r.text
        return r.json()

    def totals(self, start="11-01", end="12-31", account=None):
        params = dict(start_date="2026-" + start, end_date="2026-" + end)
        if account:
            params["account_ids"] = self.accounts[account].id
        rows = self.get("/analytics/cashflow-trend", **params)
        return tuple(sum(Decimal(str(r[k])) for r in rows)
                     for k in ("expenses", "income"))

    def purchases(self):
        self.add("A", "card", 10, "11-02")
        self.add("B", "card", 20, "11-05")


@contextmanager
def book():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    try:
        Base.metadata.create_all(engine)
        apply_patches(engine)
        with Session(engine, autoflush=False) as db:
            app = FastAPI()
            app.include_router(routes.router)
            app.dependency_overrides[routes.get_db] = lambda: db
            with TestClient(app) as client:
                yield Book(db, client)
    finally:
        engine.dispose()


def test_confirmed_payment_does_not_cross_month_or_filter_boundaries():
    with book() as b:
        b.purchases()
        b.add("Autopay", "bank", 30, "11-30", CARD)
        b.add("Payment received", "card", -30, "12-01", CARD)
        b.refresh()
        assert b.totals() == (30, 0)
        assert b.totals(account="bank") == (0, 0)
        assert b.totals(account="card") == (30, 0)
        assert b.totals("11-30", "11-30") == (0, 0)
        assert b.totals("12-01", "12-01") == (0, 0)


def test_human_confirmation_preserves_purchases():
    with book() as b:
        b.purchases()
        a = b.add("Autopay", "bank", 30, "11-22")
        c = b.add("Payment received", "card", -30, "11-22")
        b.db.commit()
        transfers.manual_pair(b.db, a.id, c.id)
        b.refresh()
        assert b.totals() == (30, 0)


def test_equal_merchant_amount_date_can_be_two_purchases():
    with book() as b:
        for key in ("one", "two"):
            b.add(key, "card", "10.05", "11-04", name="Transit")
        b.refresh()
        assert b.totals() == (Decimal("20.10"), 0)


def test_unconfirmed_suggestion_must_not_suppress_a_refund():
    with book() as b:
        b.add("purchase", "card", 100, "11-01", name="Shop")
        b.add("Tutor", "bank", 100, "11-04")
        b.add("return", "card", -100, "11-04", code="refund", name="Shop")
        # Use sync order first. A previous refund pass may already have
        # persisted the provider code as confirmed, masking this defect.
        b.refresh()
        suggested = b.totals()
        transfers.clear_auto_pairs(b.db)
        classify_refunds(b.db)
        assert suggested == b.totals() == (100, 0)


def test_duplicate_correction_matches_sql_view_and_api():
    with book() as b:
        a = b.add("original", "card", 10, "11-04")
        c = b.add("duplicate", "card", 10, "11-04")
        create_correction(b.db, a.id, c.id)
        b.db.commit()
        rows = b.db.execute(text(
            "SELECT plaid_transaction_id, expense_amount FROM effective_transactions"
        )).all()
        assert b.totals() == (10, 0)
        assert dict(rows) == {"original": 10, "duplicate": 0}


def test_replaying_same_fractional_amount_preserves_manual_pair():
    from app.services.sync_service import SyncService

    with book() as b:
        service = SyncService(client=object())  # _apply_changes performs no network I/O.
        rows = [dict(transaction_id=k, date="2026-11-05", account_id=acct,
                     amount=amt, name=k) for k, acct, amt in
                [("Autopay", "bank", 12.34), ("Payment received", "card", -12.34)]]
        service._apply_changes(b.db, b.item.id, {"added": rows})
        b.db.commit()
        tx = b.db.query(Transaction).order_by(Transaction.id).all()
        transfers.manual_pair(b.db, tx[0].id, tx[1].id)
        b.refresh()
        assert b.totals() == (0, 0)
        # Read amounts afresh from SQLite, as on a subsequent sync.
        b.db.expire_all()
        changes = service._apply_changes(b.db, b.item.id, {"added": rows})
        b.refresh()
        confirmed = b.db.query(TransferPair).filter_by(confirmed=True).count()
        assert (changes, confirmed, b.totals()) == ((0, 0, 0), 1, (0, 0))


def test_scope_and_stale_pair():
    with book() as b:
        b.accounts["bank"].nickname = "Checking"
        b.accounts["other"].nickname = "Checking Plus"
        b.add("a", "bank", 30, "11-02")
        b.add("b", "card", -30, "11-02")
        b.add("c", "other", 20, "11-01")
        b.refresh()
        assert b.get("/transactions", account_ids=b.accounts["bank"].id)["total"] == 1
        assert b.get("/analytics/overview", account_ids=b.accounts["other"].id)["needs_attention"]["transfer_pairs_pending"] == 0
        old = b.get("/transfers")["items"][0]["id"]
        b.add("d", "card", -20, "11-01")
        b.refresh()
        assert b.client.post(f"/transfers/{old}/confirm").status_code in (404, 409)
        assert not b.db.query(TransferPair).filter_by(confirmed=True).count()


def test_generic_external_transfers_must_not_be_auto_confirmed_as_internal():
    with book() as b:
        b.add("Payment to tutor", "bank", 100, "11-04", "TRANSFER_OUT_OTHER_TRANSFER_OUT")
        b.add("Receipt for work", "other", -100, "11-04", "TRANSFER_IN_OTHER_TRANSFER_IN")
        b.refresh()
        assert b.db.query(TransferPair).filter_by(confirmed=True).count() == 0


def test_late_equal_candidate_same_result_as_single_batch():
    def run(staged):
        with book() as b:
            b.add("Autopay A", "bank", 100, "11-04", CARD)
            b.add("Payment received", "card", -100, "11-04", CARD)
            if staged:
                b.refresh()
            b.add("Autopay B", "bank", 100, "11-04", CARD)
            b.refresh()
            return b.totals(), b.db.query(TransferPair).filter_by(confirmed=True).count()
    staged, once = run(True), run(False)
    assert staged == once
    assert once[1] == 0  # Neither competing debit has unique evidence.


def test_delayed_own_payment_never_inflates_ordinary_spend_or_income():
    with book() as b:
        b.purchases()
        b.add("Autopay", "bank", 30, "11-22", CARD)
        b.add("Payment received", "card", -30, "11-28", CARD)
        b.refresh()
        window = dict(start_date="2026-11-01", end_date="2026-11-30")
        days = b.get("/analytics/timeline-spikes", **window)["days"]
        line = b.get("/analytics/cumulative-spend", **window)
        summary = b.get("/analytics/spending-summary", **window)
        observed = (sum(d["amount"] for d in days),
                    [p["current"] for p in line if p["current"] is not None][-1],
                    summary["total"], b.totals())
        assert observed == (30, 30, 30, (30, 0))


        report = summary["reporting"]
        assert (report["unresolved_outgoing"], report["unresolved_incoming"]) == (30, 30)
        pair = transfers.manual_pair(b.db, 3, 4)
        assert b.get("/analytics/spending-summary", **window)["reporting"]["unresolved_count"] == 0


def test_payment_treatment_reversible_without_changing_review_state():
    with book() as b:
        tx = b.add("card debit", "bank", 17, "11-02", CARD)
        b.refresh()
        path = f"/transactions/{tx.id}/annotation"
        for kind, expected in [("external", 17), ("own", 0), ("auto", 0)]:
            response = b.client.patch(path, json={"payment_kind": kind})
            assert response.status_code == 200
            assert b.totals() == (expected, 0)
            assert b.db.scalar(text("SELECT expense_amount FROM effective_transactions")) == expected


def test_household_checks_review_and_reversal():
    with book() as b:
        b.purchases()
        out = b.add("Autopay", "bank", 30, "11-22", CARD)
        inn = b.add("Received", "card", -30, "11-28", CARD)
        b.refresh()
        path = "/analytics/data-health"
        data = b.get(path)
        statuses = {c["group"]: c["status"] for c in data["checks"]}
        assert statuses["Posted contributions"] == "pass"
        assert statuses["Sync within 48 hours"] == "review"
        assert statuses["Transfer integrity"] == "unknown"
        issue = next(i for i in data["issues"] if i.get("payment") == out.id)
        assert issue["match"] == inn.id
        assert len(issue["records"]) == 2
        pair = b.client.post("/transfers", json={"txn_a_id": out.id, "txn_b_id": inn.id}).json()
        assert not any(i.get("payment") for i in b.get(path)["issues"])
        assert b.client.delete(f"/transfers/{pair['id']}").is_success
        assert sum(bool(i.get("payment")) for i in b.get(path)["issues"]) == 2
        assert not any(i.get("match") for i in b.get(path)["issues"])


def test_source_restatement_reopens_payment():
    from app.services.sync_service import SyncService
    with book() as b:
        t = b.add("Autopay", "bank", 30, "11-22", CARD)
        b.refresh()
        assert b.client.patch(f"/transactions/{t.id}/annotation", json={"payment_kind": "own"}).is_success
        SyncService(client=object())._apply_changes(b.db, b.item.id, {"modified": [
            dict(transaction_id="Autopay", account_id="bank", amount=99.99,
                 name="Groceries", date="2026-11-22")]})
        b.refresh()
        assert b.totals() == (Decimal("99.99"), 0)


def test_canonical_payment_can_pair_after_suppressing_duplicate():
    with book() as b:
        a = b.add("Autopay", "bank", 30, "11-02", CARD)
        c = b.add("duplicate", "bank", 30, "11-02", CARD)
        create_correction(b.db, a.id, c.id)
        b.add("Received", "card", -30, "11-02", CARD)
        b.refresh()
        assert b.db.query(TransferPair).one().confirmed
        data = b.get("/analytics/data-health")
        assert not any(i["severity"] == "error" for i in data["issues"])


def test_failed_unlink_retains_local_ledger(monkeypatch):
    with book() as b:
        b.purchases()
        b.refresh()
        monkeypatch.setattr(routes, "decrypt_token", lambda token: "mock")
        def fail(*args):
            raise RuntimeError("Unavailable")
        monkeypatch.setattr(routes.PlaidClient, "remove_item", fail)
        assert b.client.post(f"/items/{b.item.id}/remove").status_code == 502
        assert b.totals() == (30, 0)


def test_refund_direction_and_retracted_code():
    from app.services.sync_service import SyncService
    with book() as b:
        t = b.add("Autopay", "bank", 30, "11-02", CARD)
        b.add("refund", "bank", -100, "11-02", code="refund")
        b.refresh()
        assert b.client.patch(f"/transactions/{t.id}/annotation",
                              json={"refund_status": "confirmed"}).status_code == 409
        SyncService(client=object())._apply_changes(b.db, b.item.id, {"modified": [
            dict(transaction_id="refund", account_id="bank", amount=-100,
                 name="Payroll", date="2026-11-02")]})
        b.refresh()
        assert b.totals() == (0, 100)


def test_unlink_resumes_after_local_failure(monkeypatch):
    from app.services.sync_service import SyncService
    import pytest
    with book() as b:
        b.purchases()
        b.refresh()
        item = b.item.id
        calls = []
        monkeypatch.setattr(routes, "decrypt_token", lambda token: "mock")
        monkeypatch.setattr(routes.PlaidClient, "remove_item", lambda self, token: calls.append(token))
        def fail(*args):
            raise RuntimeError("local cleanup")
        with monkeypatch.context() as m:
            m.setattr(routes, "mark_invalidated", fail)
            with pytest.raises(RuntimeError):
                routes.remove_item(item, b.db)
        b.db.rollback()
        assert b.item.status == "remote_removed"
        with pytest.raises(ValueError, match="removal pending"):
            SyncService(client=object()).sync_item(b.db, item)
        assert b.totals() == (30, 0)
        assert routes.remove_item(item, b.db)["status"] == "removed"
        assert calls == ["mock"]


def test_mutating_pages_restart_at_initial_cursor():
    from app.services.plaid_client import PlaidClient
    client = PlaidClient.__new__(PlaidClient)
    client._mock = False
    seen = []
    class Provider:
        def transactions_sync(self, request):
            seen.append(request.cursor)
            if len(seen) == 2:
                exc = RuntimeError()
                exc.body = '{"error_code":"TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"}'
                raise exc
            return {"removed": [{"transaction_id": str(len(seen))}],
                    "next_cursor": "partial", "has_more": len(seen) == 1}
    client._client = Provider()
    result = client.sync_transactions("mock", "initial")
    assert seen == ["initial", "partial", "initial"]
    assert result["removed"] == [{"transaction_id": "3"}]


def test_revision_blocks_stale_actions_and_survives_migration():
    with book() as b:
        out = b.add("Autopay", "bank", 30, "11-02", CARD)
        b.refresh()
        path = "/analytics/data-health"
        old = b.get(path)["revision"]
        b.add("New record", "bank", 8, "11-03")
        b.refresh()
        apply_patches(b.db.get_bind())
        apply_patches(b.db.get_bind())
        current = b.get(path)["revision"]
        def decide(revision):
            return b.client.patch(f"/transactions/{out.id}/annotation",
                                  headers={"X-Ledger-Revision": str(revision)},
                                  json={"payment_kind": "external"})
        assert current > old
        assert decide(old).status_code == 409
        assert b.totals() == (8, 0)
        b.db.rollback()
        assert decide(current).is_success
        assert b.totals() == (38, 0)


def test_weak_hint_keeps_money_in_totals_until_explicit_decision():
    with book() as b:
        tx = b.add("Credit card payment", "bank", 81, "11-01")
        b.add("Fee", "bank", 1, "11-01")
        b.refresh()
        path = f"/transactions/{tx.id}/annotation"
        assert b.client.patch(path, json={"reviewed": True}).is_success
        assert b.get("/transactions", q="is:needs-review")["total"] == 1
        assert b.get("/transactions", q="is:card-payment-review")["total"] == 0
        assert b.totals() == (82, 0)
        assert any(i.get("payment") == tx.id for i in b.get("/analytics/data-health")["issues"])
        assert b.client.patch(path, json={"payment_kind": "own"}).is_success
        assert b.totals() == (1, 0)
        assert b.get("/transactions", q="is:needs-review")["total"] == 0


def test_one_leg_external_and_payment_reversal_are_not_matched_on_same_account():
    with book() as b:
        out = b.add("Autopay", "bank", 30, "11-02", CARD)
        b.add("Reversal", "bank", -30, "11-03", CARD)
        b.refresh()
        assert b.get("/transactions", q="is:card-payment-review")["total"] == 1
        assert b.db.query(TransferPair).count() == 0
        assert b.client.patch(f"/transactions/{out.id}/annotation", json={"payment_kind": "external"}).is_success
        assert b.totals()[0] == 30


def test_repeated_delayed_payments_are_unique_within_each_window():
    with book() as b:
        expected = {}
        for month in ("10", "11"):
            debit = b.add("debit" + month, "bank", 30, month + "-01", CARD)
            credit = b.add("receipt" + month, "card", -30, month + "-07", CARD)
            expected[debit.id] = credit.id
        b.refresh()
        def suggestions():
            return {i["payment"]: i["match"] for i in b.get("/analytics/data-health")["issues"]
                    if i.get("match")}
        assert suggestions() == expected
        assert b.get("/transfers")["total"] == 0
        assert b.client.post("/transfers", json={"txn_a_id": debit.id, "txn_b_id": credit.id}).is_success
        del expected[debit.id]
        assert suggestions() == expected


def test_delayed_match_requires_uniqueness_on_both_sides():
    for side in ("bank", "card"):
        with book() as b:
            b.add("out", "bank", 30, "11-01", CARD)
            b.add("in", "card", -30, "11-09", CARD)
            if side == "bank":
                b.add("other out", side, 30, "11-02", CARD)
            else:
                b.add("other in", side, -30, "11-10", CARD)
            b.refresh()
            assert not any(i.get("match") for i in b.get("/analytics/data-health")["issues"])


def test_route_reuse_requires_consent_and_the_same_directed_accounts():
    for remember in (False, True):
        with book() as b:
            def movement(key, destination, day):
                debit = b.add(key + "-out", "bank", 42, day, name="Savings sweep")
                credit = b.add(key + "-in", destination, -42, day, name="Sweep received")
                return debit.id, credit.id

            transfers.manual_pair(b.db, *movement("first", "other", "10-01"), remember=remember)
            same, _ = movement("same", "other", "11-01")
            different, _ = movement("different", "card", "11-20")
            b.refresh()
            pairs = {p.txn_out_id: p for p in b.db.query(TransferPair)}
            assert pairs[same].confirmed is remember
            assert not pairs[different].confirmed
