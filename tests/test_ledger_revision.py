from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.db.session import SessionLocal
from app.models.models import Item, SyncState
from tests.conftest import AUTH_HEADERS


def test_revision_headers_cover_lists_reports_and_committed_sync_changes():
    with TestClient(app) as client:
        assert client.get("/ledger/revision").status_code == 401
        def revision(path):
            response = client.get(path, headers=AUTH_HEADERS)
            assert response.is_success, response.text
            assert "no-store" in response.headers["cache-control"]
            version = int(response.headers["x-ledger-revision"])
            if path in ("/ledger/revision", "/analytics/data-health"):
                assert response.json()["revision"] == version
            if path == "/analytics/cashflow-trend":
                assert isinstance(response.json(), list)
            return version

        first = revision("/ledger/revision")
        for path in ("/transactions", "/analytics/data-health", "/analytics/spending-summary",
                     "/analytics/cashflow-trend", "/transfers", "/analytics/accounts-summary"):
            assert revision(path) == first
        with SessionLocal() as db:
            item = Item(plaid_item_id="demo", access_token_encrypted="mock")
            db.add(item)
            db.flush()
            state = SyncState(item_id=item.id)
            db.add(state)
            db.commit()
            second = revision("/analytics/data-health")
            assert second > first
            state.last_error_code = "incomplete"
            db.commit()
            third = revision("/ledger/revision")
            assert third > second
            db.execute(text("UPDATE sync_state SET last_error_code=NULL"))
            db.rollback()
            assert revision("/transactions") == third
