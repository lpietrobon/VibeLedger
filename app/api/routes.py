from datetime import date, timedelta
import calendar
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Literal
from decimal import Decimal
from pydantic import BaseModel, Field, model_validator
import logging
import json
import os
import subprocess
import time

from fastapi import Request, Response, APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import utcnow
from app.db.session import SessionLocal
from app.services.plaid_client import PlaidClient
from app.models.models import (
    Account,
    AccountBalanceSnapshot,
    BalanceCheckpoint,
    AnnotationFingerprint,
    CategoryDecisionEvent,
    CategoryRule,
    ConnectSession,
    DuplicateCorrection,
    Item,
    RejectedTransferPair,
    RecurringOverride,
    SyncRun,
    SyncState,
    Transaction,
    TransactionAnnotation,
    TransferPair,
)
from app.schemas.plaid import (
    BatchPatchAnnotationRequest,
    CategoryRuleApplyRequest,
    CategoryRuleCreateRequest,
    CategoryRulePatchRequest,
    CategoryRulePreviewRequest,
    CategoryRuleRecomputeRequest,
    ConnectCompleteRequest,
    CreateConnectSessionRequest,
    DuplicateCorrectionCreateRequest,
    PatchAccountRequest,
    PatchAnnotationRequest,
    RecurringStatusRequest,
    TransferCreateRequest,
)
from app.services.security import decrypt_token, encrypt_token
from app.services.sync_service import SyncInProgressError, SyncService
from app.services.connect_service import ConnectService
from app.services import transfer_detector
from app.services.account_domain import spending_activity, spending_account_ids, spending_transfer_predicate
from app.services.accounting import (
    card_signal,
    comparison_bounds,
    comparison_reporting,
    currency_reporting,
    exclude_confirmed_transfers,
    expense_amount,
    income_amount,
    is_refund,
    posted_activity,
    reporting_scope,
    unresolved,
    weak_payment,
)
from app.services.duplicate_corrections import (
    active_duplicate_ids,
    create_correction,
    mark_invalidated,
    response as duplicate_response,
)
from app.services.refund_detector import classify_refunds
from app.services.category_catalog import merge_catalog
from app.services.recurring_detector import detect_recurring
from app.services.timeline_spikes import detect_spikes
from app.services.search_query import (
    IS_VALUES,
    SEARCH_FIELDS,
    parse_query,
    suggestion_context,
)
from app.services.category_resolver import (
    PLAID_DETAILED_FRIENDLY_MAP,
    PLAID_FRIENDLY_MAP,
    compile_rules,
    find_first_matching_rule,
    resolve_effective_category,
)

router = APIRouter()
logger = logging.getLogger(__name__)

_CONNECT_TUNNEL_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "connect_funnel.sh"


def _friendly_plaid_case():
    """SQL CASE mapping raw Plaid primary -> friendly category, built from the
    shared PLAID_FRIENDLY_MAP so the API matches the effective_transactions view."""
    whens = [
        (Transaction.plaid_category_primary == plaid, friendly)
        for plaid, friendly in PLAID_FRIENDLY_MAP.items()
    ]
    detailed_whens = [
        (
            func.json_extract(
                Transaction.raw_json,
                "$.personal_finance_category.detailed",
            ) == plaid,
            friendly,
        )
        for plaid, friendly in PLAID_DETAILED_FRIENDLY_MAP.items()
    ]
    detailed_case = case(*detailed_whens, else_=None)
    return func.coalesce(
        detailed_case,
        case(*whens, else_=Transaction.plaid_category_primary),
    )


def _plaid_detailed_category_expr():
    return func.json_extract(
        Transaction.raw_json,
        "$.personal_finance_category.detailed",
    )


def _effective_category_expr():
    return func.coalesce(
        TransactionAnnotation.user_category,
        TransactionAnnotation.rule_category,
        _friendly_plaid_case(),
        "uncategorized",
    )


def _category_source_expr():
    return case(
        (TransactionAnnotation.user_category.is_not(None), "manual"),
        (TransactionAnnotation.rule_category.is_not(None), "rule"),
        (Transaction.plaid_category_primary.is_not(None), "plaid"),
        else_="default",
    )


def _effective_merchant_expr():
    return func.coalesce(
        TransactionAnnotation.merchant_name_override,
        Transaction.merchant_name,
    )


def _effective_account_name_expr():
    return func.coalesce(
        Account.nickname,
        Account.name + " ··" + Account.mask,
    )


def _run_connect_tunnel(action: str) -> None:
    if os.getenv("CONNECT_TUNNEL_AUTOMATION", "0") != "1":
        return

    strict = os.getenv("CONNECT_TUNNEL_STRICT", "1") == "1"
    try:
        proc = subprocess.run(
            [str(_CONNECT_TUNNEL_SCRIPT), action],
            cwd=str(_CONNECT_TUNNEL_SCRIPT.parent.parent),
            check=True,
            capture_output=True,
            text=True,
        )
        if proc.stdout.strip():
            logger.info("connect tunnel %s: %s", action, proc.stdout.strip())
    except Exception as e:
        if strict:
            raise RuntimeError(f"connect tunnel {action} failed: {e}") from e
        logger.warning("connect tunnel %s failed: %s", action, e)


def get_db(request: Request, response: Response):
    db = SessionLocal()
    try:
        path = request.scope["route"].path
        if request.method == "GET" and path != "/health" and not path.startswith("/connect/"):
            # sqlite3 legacy transaction mode does not start a transaction on
            # SELECT. Pin all queries in this response to the same snapshot.
            db.connection().exec_driver_sql("BEGIN")
            version = db.scalar(text("SELECT version FROM ledger_revision WHERE id=1"))
            response.headers["X-Ledger-Revision"] = str(version)
            response.headers["Cache-Control"] = "private, no-store"
        yield db
    finally:
        db.close()


def current_review(db: Session = Depends(get_db), x_ledger_revision: int | None = Header(None)):
    if x_ledger_revision is None:
        return
    # Acquire the SQLite write lock before checking, through the caller's commit.
    matched = db.execute(text(
        "UPDATE ledger_revision SET version=version WHERE id=1 AND version=:version"
    ), {"version": x_ledger_revision})
    if not matched.rowcount:
        raise HTTPException(409, "Ledger changed. Refresh before deciding.")


@router.get("/ledger/revision")
def ledger_revision(db: Session = Depends(get_db)):
    return {"revision": db.scalar(text("SELECT version FROM ledger_revision WHERE id=1"))}


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    status = "ok" if db_ok else "degraded"
    return {"status": status, "service": "vibeledger", "db": "ok" if db_ok else "unreachable"}


@router.post("/connect/sessions")
def create_connect_session(payload: CreateConnectSessionRequest, db: Session = Depends(get_db)):
    user_id = payload.user_id

    try:
        _run_connect_tunnel("open")
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    client = PlaidClient()
    link_token = client.create_link_token(user_id)["link_token"]

    session = ConnectService().create_session(db, user_id=user_id, link_token=link_token)
    connect_url = f"{settings.app_base_url}/connect/start?session={session.session_token}"
    return {
        "session_token": session.session_token,
        "expires_at": session.expires_at.isoformat(),
        "connect_url": connect_url,
    }


@router.post("/items/{item_id}/investments/connect")
def create_investment_update_session(item_id: int, db: Session = Depends(get_db)):
    if not settings.investment_link_enabled:
        raise HTTPException(status_code=409, detail="Investment linking is not released yet")
    item = db.get(Item, item_id)
    if not item or item.status != "active":
        raise HTTPException(status_code=404, detail="active item not found")
    try:
        link_token = PlaidClient().create_investment_update_token(
            "default-user", decrypt_token(item.access_token_encrypted)
        )["link_token"]
        _run_connect_tunnel("open")
    except Exception:
        # Provider exceptions may contain credentials; never reflect their body.
        raise HTTPException(status_code=502, detail="Unable to prepare investment consent") from None
    session = ConnectService().create_session(
        db, link_token=link_token, purpose="investment_update",
        plaid_item_id=item.plaid_item_id,
    )
    return {
        "session_token": session.session_token,
        "expires_at": session.expires_at.isoformat(),
        "connect_url": f"{settings.app_base_url}/connect/start?session={session.session_token}",
    }


@router.get("/connect/start", response_class=HTMLResponse)
def connect_start(session: str, db: Session = Depends(get_db)):
    svc = ConnectService()
    active = svc.get_active_session(db, session)
    if not active:
        raise HTTPException(status_code=400, detail="invalid or expired session")

    if not active.link_token and active.purpose != "bank":
        raise HTTPException(status_code=400, detail="missing update token; create a new session")

    if not active.link_token:
        client = PlaidClient()
        active.link_token = client.create_link_token(active.user_id)["link_token"]
        db.commit()

    link_token = active.link_token

    html = f"""
<!doctype html>
<html>
  <head><title>VibeLedger Connect</title></head>
  <body>
    <h3>Connect your account to VibeLedger</h3>
    <button id='link-button'>Connect with Plaid</button>
    <script src='https://cdn.plaid.com/link/v2/stable/link-initialize.js'></script>
    <script>
      const sessionToken = {json.dumps(session)};
      const linkToken = {json.dumps(link_token)};
      window.localStorage.setItem('vibeledger_connect_session', sessionToken);
      window.localStorage.setItem('vibeledger_link_token', linkToken);
      const handler = Plaid.create({{
        token: linkToken,
        onSuccess: async (public_token, metadata) => {{
          const completePath = window.location.pathname.replace(/\\/start$/, '/complete');
          const resp = await fetch(completePath, {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ session_token: sessionToken, public_token }})
          }});
          if (resp.ok) {{
            document.body.innerHTML = '<h3>Account connected. You can return to Discord.</h3>';
          }} else {{
            document.body.innerHTML = '<h3>Failed to connect. Please retry.</h3>';
          }}
        }}
      }});
      document.getElementById('link-button').onclick = () => handler.open();
    </script>
  </body>
</html>
"""
    return HTMLResponse(content=html)


@router.get("/connect/oauth", response_class=HTMLResponse)
def connect_oauth():
    html = """
<!doctype html>
<html>
  <head><title>VibeLedger Connect</title></head>
  <body>
    <h3>Returning to Plaid...</h3>
    <script src='https://cdn.plaid.com/link/v2/stable/link-initialize.js'></script>
    <script>
      const sessionToken = window.localStorage.getItem('vibeledger_connect_session');
      const linkToken = window.localStorage.getItem('vibeledger_link_token');
      if (!sessionToken || !linkToken) {
        document.body.innerHTML = '<h3>Connection session not found. Please generate a new secure link.</h3>';
      } else {
        const completePath = window.location.pathname.replace(/\\/oauth$/, '/complete');
        const handler = Plaid.create({
          token: linkToken,
          receivedRedirectUri: window.location.href,
          onSuccess: async (public_token, metadata) => {
            const resp = await fetch(completePath, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ session_token: sessionToken, public_token })
            });
            if (resp.ok) {
              window.localStorage.removeItem('vibeledger_connect_session');
              window.localStorage.removeItem('vibeledger_link_token');
              document.body.innerHTML = '<h3>Account connected. You can return to VibeLedger.</h3>';
            } else {
              document.body.innerHTML = '<h3>Failed to connect. Please retry.</h3>';
            }
          }
        });
        handler.open();
      }
    </script>
  </body>
</html>
"""
    return HTMLResponse(content=html)


@router.post("/connect/complete")
def connect_complete(payload: ConnectCompleteRequest, db: Session = Depends(get_db)):
    session_token = payload.session_token
    public_token = payload.public_token

    svc = ConnectService()
    active = svc.get_active_session(db, session_token)
    if not active:
        raise HTTPException(status_code=400, detail="invalid or expired session")

    client = PlaidClient()
    if active.purpose == "investment_update":
        item = db.query(Item).filter(Item.plaid_item_id == active.plaid_item_id, Item.status == "active").first()
        if not item:
            raise HTTPException(status_code=409, detail="original connection no longer available")
        try:
            readiness = client.get_investment_readiness(decrypt_token(item.access_token_encrypted))
        except Exception:
            raise HTTPException(status_code=502, detail="Unable to verify investment consent") from None
        if readiness["investment_products"]["consented_products"] is not True:
            raise HTTPException(status_code=409, detail="Investment consent not yet confirmed by provider")
        # A callback is not coverage proof. No exchange, account write or sync.
        active.status = "completed"
        active.completed_at = utcnow()
        db.commit()
        cleanup_pending = False
        try:
            _run_connect_tunnel("close")
        except RuntimeError:
            cleanup_pending = True
            logger.warning("Investment consent completed; tunnel cleanup pending")
        return {"status": "consented", "item_id": item.plaid_item_id,
                "coverage_verified": False, "cleanup_pending": cleanup_pending}
    if not public_token:
        raise HTTPException(status_code=400, detail="public_token required for a new connection")
    resp = client.exchange_public_token(public_token)

    existing = db.query(Item).filter(Item.plaid_item_id == resp["item_id"]).first()
    if not existing:
        existing = Item(
            plaid_item_id=resp["item_id"],
            access_token_encrypted=encrypt_token(resp["access_token"]),
            status="active",
        )
        db.add(existing)
    else:
        existing.access_token_encrypted = encrypt_token(resp["access_token"])
        existing.status = "active"

    active.status = "completed"
    active.plaid_item_id = resp["item_id"]
    active.completed_at = utcnow()
    db.commit()

    try:
        _run_connect_tunnel("close")
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    return {"status": "linked", "item_id": resp["item_id"]}


@router.get("/connect/sessions/{session_token}")
def connect_session_status(session_token: str, db: Session = Depends(get_db)):
    session = db.query(ConnectSession).filter(ConnectSession.session_token == session_token).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    return {
        "status": session.status,
        "created_at": session.created_at.isoformat(),
        "expires_at": session.expires_at.isoformat(),
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        "item_id": session.plaid_item_id,
    }


@router.post("/items/{item_id}/remove", dependencies=[Depends(current_review)])
def remove_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="item not found")

    if item.status != "remote_removed":
        item.status = "unlink_pending"
        db.commit()
        try:
            access_token = decrypt_token(item.access_token_encrypted)
            PlaidClient().remove_item(access_token)
        except Exception:
            raise HTTPException(502, "Could not verify unlink. Local history retained.") from None
        # Keep remote success durable even if the local cleanup rolls back.
        item.status = "remote_removed"
        item.access_token_encrypted = ""
        db.commit()

    account_ids = [a.id for a in db.query(Account.id).filter(Account.item_id == item_id)]
    txn_ids = [t.id for t in db.query(Transaction.id).filter(Transaction.item_id == item_id)]

    if txn_ids:
        for txn_id in txn_ids:
            mark_invalidated(db, txn_id, "source item removed")
        db.query(TransactionAnnotation).filter(
            TransactionAnnotation.refund_match_transaction_id.in_(txn_ids)
        ).update(
            {
                TransactionAnnotation.refund_status: None,
                TransactionAnnotation.refund_match_transaction_id: None,
                TransactionAnnotation.refund_reason: None,
            },
            synchronize_session=False,
        )
        # A fingerprint still claiming one of these transactions would look
        # applied forever; see list_annotation_fingerprints.
        db.query(AnnotationFingerprint).filter(
            AnnotationFingerprint.applied_transaction_id.in_(txn_ids)
        ).update(
            {AnnotationFingerprint.applied_transaction_id: None},
            synchronize_session=False,
        )
        db.query(TransferPair).filter(
            or_(TransferPair.txn_out_id.in_(txn_ids), TransferPair.txn_in_id.in_(txn_ids))
        ).delete(synchronize_session=False)
        db.query(RejectedTransferPair).filter(
            or_(RejectedTransferPair.txn_out_id.in_(txn_ids), RejectedTransferPair.txn_in_id.in_(txn_ids))
        ).delete(synchronize_session=False)
        # Fingerprints intentionally survive item removal so a later relink can
        # restore a user decision.  They must not remain marked as applied to
        # the transaction row that is about to disappear.
        db.query(AnnotationFingerprint).filter(
            AnnotationFingerprint.applied_transaction_id.in_(txn_ids)
        ).update(
            {
                AnnotationFingerprint.applied_transaction_id: None,
                AnnotationFingerprint.applied_at: None,
            },
            synchronize_session=False,
        )
        db.query(CategoryDecisionEvent).filter(CategoryDecisionEvent.transaction_id.in_(txn_ids)).delete(
            synchronize_session=False
        )
        db.query(TransactionAnnotation).filter(TransactionAnnotation.transaction_id.in_(txn_ids)).delete(
            synchronize_session=False
        )
        db.query(Transaction).filter(Transaction.item_id == item_id).delete(synchronize_session=False)

    from app.services.investment_sync import remove_investment_data
    remove_investment_data(db, item_id, account_ids)

    if account_ids:
        db.query(BalanceCheckpoint).filter(BalanceCheckpoint.account_id.in_(account_ids)).delete(
            synchronize_session=False
        )
        db.query(AccountBalanceSnapshot).filter(AccountBalanceSnapshot.account_id.in_(account_ids)).delete(
            synchronize_session=False
        )
        db.query(Account).filter(Account.item_id == item_id).delete(synchronize_session=False)

    db.query(SyncRun).filter(SyncRun.item_id == item_id).delete(synchronize_session=False)
    db.query(SyncState).filter(SyncState.item_id == item_id).delete(synchronize_session=False)
    db.delete(item)
    db.commit()

    return {"status": "removed", "item_id": item_id}


@router.get("/duplicate-corrections")
def list_duplicate_corrections(db: Session = Depends(get_db)):
    corrections = db.query(DuplicateCorrection).order_by(DuplicateCorrection.id).all()
    return {"items": [duplicate_response(correction) for correction in corrections]}


@router.post("/duplicate-corrections")
def create_duplicate_correction(
    payload: DuplicateCorrectionCreateRequest,
    db: Session = Depends(get_db),
):
    correction = create_correction(
        db,
        payload.canonical_transaction_id,
        payload.duplicate_transaction_id,
    )
    db.commit()
    return duplicate_response(correction)


@router.delete("/duplicate-corrections/{correction_id}")
def reverse_duplicate_correction(correction_id: int, db: Session = Depends(get_db)):
    correction = db.get(DuplicateCorrection, correction_id)
    if not correction:
        raise HTTPException(status_code=404, detail="duplicate correction not found")
    if correction.status != "active":
        raise HTTPException(status_code=400, detail="duplicate correction is not active")
    correction.status = "reversed"
    correction.invalidation_reason = None
    db.commit()
    return {"id": correction.id, "status": correction.status}


@router.post("/sync/item/{item_id}/historical")
def sync_item_historical(
    item_id: int,
    start_date: date = Query(..., description="Start date for historical sync (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date for historical sync (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    try:
        return SyncService().sync_item_historical(db, item_id, start_date, end_date)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SyncInProgressError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except HTTPException:
        raise
    except Exception:
        logger.exception("historical sync failed for item %d", item_id)
        raise HTTPException(status_code=502, detail="historical sync failed")


@router.post("/sync/item/{item_id}")
def sync_item(item_id: int, db: Session = Depends(get_db)):
    try:
        return SyncService().sync_item(db, item_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SyncInProgressError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except HTTPException:
        raise
    except Exception:
        logger.exception("sync failed for item %d", item_id)
        raise HTTPException(status_code=502, detail="sync failed")


@router.post("/sync/all")
def sync_all(db: Session = Depends(get_db)):
    items = db.query(Item).filter(Item.status == "active").all()
    if not items:
        return {"results": [], "summary": "no active items"}

    service = SyncService()
    results = []
    for item in items:
        try:
            result = service.sync_item(db, item.id)
            results.append({"item_id": item.id, "plaid_item_id": item.plaid_item_id, **result})
        except SyncInProgressError:
            results.append({"item_id": item.id, "plaid_item_id": item.plaid_item_id, "status": "skipped", "reason": "sync already in progress"})
        except Exception:
            logger.exception("sync failed for item %d", item.id)
            results.append({"item_id": item.id, "plaid_item_id": item.plaid_item_id, "status": "error", "reason": "sync failed"})

    succeeded = sum(1 for r in results if r.get("status") == "success")
    return {"results": results, "summary": f"{succeeded}/{len(results)} items synced"}


def _contains(expr, value: str):
    return func.lower(expr).like(f"%{value.strip().lower()}%")


def _apply_search_query(query, parsed):
    """Turn a ParsedQuery (app/services/search_query.py) into SQL filters.

    Multiple values for the same field OR together; different fields AND."""
    if parsed.merchant:
        query = query.filter(
            or_(*[_contains(_effective_merchant_expr(), v) for v in parsed.merchant])
        )
    if parsed.account:
        query = query.filter(
            or_(*[_contains(_effective_account_name_expr(), v) for v in parsed.account])
        )
    if parsed.category:
        # A parent matches its children: FOOD also matches FOOD/DINING.
        clauses = []
        for value in parsed.category:
            needle = value.strip().lower()
            clauses.append(
                or_(
                    func.lower(_effective_category_expr()) == needle,
                    func.lower(_effective_category_expr()).like(f"{needle}/%"),
                )
            )
        query = query.filter(or_(*clauses))
    if parsed.amount_min is not None:
        query = query.filter(func.abs(Transaction.amount) > parsed.amount_min)
    if parsed.amount_max is not None:
        query = query.filter(func.abs(Transaction.amount) < parsed.amount_max)
    if parsed.date_from:
        query = query.filter(Transaction.date >= parsed.date_from)
    if parsed.date_to:
        query = query.filter(Transaction.date <= parsed.date_to)

    if "card-payment-review" in parsed.flags:
        query = posted_activity(query).filter(unresolved())
    if "needs-review" in parsed.flags:
        query = posted_activity(query).filter(or_(
            unresolved(), weak_payment(), TransactionAnnotation.refund_status == "likely",
            Transaction.id.in_(select(TransferPair.txn_out_id).where(TransferPair.confirmed.is_(False))),
            Transaction.id.in_(select(TransferPair.txn_in_id).where(TransferPair.confirmed.is_(False)))))
    if "unreviewed" in parsed.flags:
        query = query.filter(
            or_(
                TransactionAnnotation.reviewed.is_(None),
                TransactionAnnotation.reviewed == False,  # noqa: E712
            )
        )
    if "reviewed" in parsed.flags:
        query = query.filter(TransactionAnnotation.reviewed == True)  # noqa: E712
    if "uncategorized" in parsed.flags:
        query = query.filter(func.lower(_effective_category_expr()) == "uncategorized")
    if "refund" in parsed.flags:
        query = query.filter(is_refund())
    if "likely-refund" in parsed.flags:
        query = query.filter(TransactionAnnotation.refund_status == "likely")
    if "not-transfer" in parsed.flags:
        # Same exclusion the analytics counts use, so a count and the search
        # that drills into it can describe the same set.
        query = _apply_transfer_exclusion(query, include_transfers=False)
    if "spend" in parsed.flags:
        query = posted_activity(query, include_transfers=False).filter(expense_amount() != 0)
    if "pending" in parsed.flags:
        query = query.filter(Transaction.pending == True)  # noqa: E712

    for word in parsed.text:
        query = query.filter(
            or_(
                _contains(Transaction.name, word),
                _contains(_effective_merchant_expr(), word),
                _contains(_effective_category_expr(), word),
            )
        )
    return query


@router.get("/transactions/search-suggestions")
def transaction_search_suggestions(
    db: Session = Depends(get_db),
    q: str | None = Query(default=None, description="Partial query being typed"),
    limit: int = Query(default=20, ge=1, le=50),
):
    """Context-aware suggestions powering the search bar dropdown.

    With no input (or between tokens) this returns the field menu — that list is
    what removes the need to remember the syntax. Inside a `field:` token it
    returns real values from the ledger."""
    context, field_key, active = suggestion_context(q)

    if context == "field":
        prefix = active.strip().lower()
        fields = [
            {"value": f.token, "label": f.label, "hint": f.hint, "has_values": f.has_values}
            for f in SEARCH_FIELDS
            if not prefix or prefix in f.label.lower() or f.token.startswith(prefix)
        ]
        return {
            "context": "field",
            "field": None,
            "replace_token": active,
            "suggestions": fields[:limit],
        }

    value_prefix = active.partition(":")[2].strip().lower()
    token_prefix = active.partition(":")[0] + ":"

    if field_key == "is":
        return {
            "context": "value",
            "field": "is",
            "replace_token": active,
            "suggestions": [
                {"value": f"is:{value}", "label": value, "hint": hint, "has_values": False}
                for value, hint in IS_VALUES
                if not value_prefix or value.startswith(value_prefix)
            ][:limit],
        }

    expr = {
        "merchant": _effective_merchant_expr(),
        "category": _effective_category_expr(),
        "account": _effective_account_name_expr(),
    }[field_key]

    rows = (
        db.query(expr.label("value"), func.count(Transaction.id).label("n"))
        .join(Account, Account.id == Transaction.account_id)
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
        .filter(expr.is_not(None), Transaction.account_id.in_(spending_account_ids()))
        .group_by(expr)
        .order_by(func.count(Transaction.id).desc())
        .all()
    )
    suggestions = [
        {
            "value": f"{token_prefix}{_quote_value(str(value))}",
            "label": str(value),
            "hint": f"{count} transaction{'s' if count != 1 else ''}",
            "has_values": False,
        }
        for value, count in rows
        if value and (not value_prefix or value_prefix in str(value).lower())
    ]
    return {
        "context": "value",
        "field": field_key,
        "replace_token": active,
        "suggestions": suggestions[:limit],
    }


def _quote_value(value: str) -> str:
    return f'"{value}"' if " " in value else value


@router.get("/categories")
def list_categories(
    db: Session = Depends(get_db),
    limit: int = Query(default=500, ge=1, le=2000),
):
    """The category vocabulary for pickers: every category in use, plus rule
    targets and a curated starter set.

    `count` is the number of transactions currently resolving to that category
    (0 for rule/default entries that nothing matches yet); `source` is
    ledger|rule|default. Case variants are merged — notably the SQL fallback
    literal 'uncategorized' and a manual "UNCATEGORIZED" annotation."""
    expr = _effective_category_expr()
    ledger_rows = (
        db.query(expr.label("value"), func.count(Transaction.id).label("n"))
        .join(Account, Account.id == Transaction.account_id)
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
        .filter(expr.is_not(None), Transaction.account_id.in_(spending_account_ids()))
        .group_by(expr)
        .all()
    )
    # A rule's target is a category the user coined, even with nothing matching
    # it yet — and disabled rules still carry intent.
    rule_categories = [
        row[0] for row in db.query(CategoryRule.assigned_category).distinct().all() if row[0]
    ]

    items = merge_catalog([(value, count) for value, count in ledger_rows], rule_categories)
    return {"items": items[:limit]}


@router.get("/transactions")
def list_transactions(
    account_ids: Annotated[list[int] | None, Query()] = None,
    transaction_id: int | None = None,
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Search name, merchant, or category"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    sort: Literal["date", "amount"] = Query(default="date"),
    order: Literal["asc", "desc"] = Query(default="desc"),
):
    effective_category = _effective_category_expr().label("effective_category")
    category_source = _category_source_expr().label("category_source")
    effective_merchant = _effective_merchant_expr().label("effective_merchant")
    effective_account_name = _effective_account_name_expr().label("effective_account_name")
    plaid_category_detailed = _plaid_detailed_category_expr().label("plaid_category_detailed")
    plaid_category_friendly = _friendly_plaid_case().label("plaid_category_friendly")

    base = db.query(
        Transaction,
        TransactionAnnotation,
        effective_category,
        category_source,
        effective_merchant,
        effective_account_name,
        plaid_category_detailed,
        plaid_category_friendly,
    ).join(
        Account,
        Account.id == Transaction.account_id,
    ).outerjoin(
        TransactionAnnotation,
        Transaction.id == TransactionAnnotation.transaction_id,
    )

    base = spending_activity(base)
    base = _apply_account_filter(base, account_ids)
    if transaction_id is not None:
        base = base.filter(Transaction.id == transaction_id)
    if start_date:
        base = base.filter(Transaction.date >= start_date)
    if end_date:
        base = base.filter(Transaction.date <= end_date)
    if category:
        # Case-insensitive: the value a picker offers comes from /categories,
        # which merges case variants ('uncategorized' and a manual
        # 'UNCATEGORIZED' collapse into one row), and the SQL fallback literal
        # is lowercase. An exact match would answer that merged value with an
        # empty list.
        base = base.filter(func.lower(_effective_category_expr()) == category.lower())
    if q:
        base = _apply_search_query(base, parse_query(q))

    total = base.with_entities(func.count(Transaction.id)).scalar()
    sort_column = Transaction.date if sort == "date" else func.abs(Transaction.amount)
    direction = sort_column.asc if order == "asc" else sort_column.desc
    rows = (
        base.order_by(direction(), Transaction.id.asc())
        .limit(limit)
        .offset(offset)
        .all()
    )

    # This list deliberately shows everything, transfers included — but a row
    # excluded from spend/income analytics should say so, otherwise money
    # silently goes missing from the totals with no visible cause.
    page_ids = [row[0].id for row in rows]
    pair_by_txn: dict[int, tuple[int, bool]] = {}
    duplicate_by_txn: dict[int, str] = {}
    if page_ids:
        pair_rows = db.query(
            TransferPair.id, TransferPair.txn_out_id, TransferPair.txn_in_id, TransferPair.confirmed
        ).filter(
            spending_transfer_predicate(TransferPair),
            or_(
                TransferPair.txn_out_id.in_(page_ids),
                TransferPair.txn_in_id.in_(page_ids),
            )
        ).all()
        for pair_id, out_id, in_id, confirmed in pair_rows:
            pair_by_txn[out_id] = (pair_id, confirmed)
            pair_by_txn[in_id] = (pair_id, confirmed)
        duplicate_rows = db.query(
            DuplicateCorrection.canonical_transaction_id,
            DuplicateCorrection.duplicate_transaction_id,
        ).filter(
            DuplicateCorrection.status == "active",
            or_(
                DuplicateCorrection.canonical_transaction_id.in_(page_ids),
                DuplicateCorrection.duplicate_transaction_id.in_(page_ids),
            ),
        ).all()
        for canonical_id, duplicate_id in duplicate_rows:
            duplicate_by_txn[canonical_id] = "canonical"
            duplicate_by_txn[duplicate_id] = "duplicate"

    held_ids = {k for k, in posted_activity(db.query(Transaction.id).outerjoin(
        TransactionAnnotation, TransactionAnnotation.transaction_id == Transaction.id
    )).filter(Transaction.id.in_(page_ids), unresolved())}
    return {
        "total": total,
        "items": [
            {
                "id": t.id,
                "unresolved": t.id in held_ids,
                "plaid_transaction_id": t.plaid_transaction_id,
                "date": str(t.date),
                "amount": round(float(t.amount), 2),
                "name": t.name,
                "merchant_name": t.merchant_name,
                "effective_merchant": resolved_merchant,
                "effective_account_name": resolved_account_name,
                "pending": t.pending,
                "plaid_category_primary": t.plaid_category_primary,
                "plaid_category_detailed": plaid_detailed,
                "plaid_category_friendly": plaid_friendly,
                "effective_category": resolved_category,
                "category_source": resolved_source,
                "rule_id": a.rule_id if (a and resolved_source == "rule") else None,
                "transfer_pair_id": pair_by_txn.get(t.id, (None, None))[0],
                "is_transfer": pair_by_txn.get(t.id, (None, False))[1] is True,
                "is_transfer_candidate": pair_by_txn.get(t.id, (None, False))[1] is False and t.id in pair_by_txn,
                "duplicate_status": duplicate_by_txn.get(t.id),
                "payment_kind": a.payment_kind if a else None,
                "refund_status": a.refund_status if a else None,
                "refund_match_transaction_id": a.refund_match_transaction_id if a else None,
                "refund_reason": a.refund_reason if a else None,
                "annotation": {
                    "user_category": a.user_category if a else None,
                    "merchant_name_override": a.merchant_name_override if a else None,
                    "notes": a.notes if a else None,
                    "reviewed": a.reviewed if a else False,
                },
            }
            for (
                t,
                a,
                resolved_category,
                resolved_source,
                resolved_merchant,
                resolved_account_name,
                plaid_detailed,
                plaid_friendly,
            ) in rows
        ],
    }


@router.patch("/transactions/{transaction_id}/annotation", dependencies=[Depends(current_review)])
def patch_annotation(transaction_id: int, payload: PatchAnnotationRequest, db: Session = Depends(get_db)):
    tx = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="transaction not found")

    _apply_annotation_payload(db, tx, payload)

    db.commit()
    if payload.refund_status == "auto":
        classify_refunds(db)
    return {"status": "ok", "transaction_id": transaction_id}


@router.patch("/transactions/annotations/batch")
def patch_annotations_batch(payload: BatchPatchAnnotationRequest, db: Session = Depends(get_db)):
    transaction_ids = list(dict.fromkeys(payload.transaction_ids))
    rows = db.query(Transaction).filter(Transaction.id.in_(transaction_ids)).all()
    found_ids = {tx.id for tx in rows}
    missing_ids = [tx_id for tx_id in transaction_ids if tx_id not in found_ids]
    if missing_ids:
        raise HTTPException(status_code=404, detail={"missing_transaction_ids": missing_ids})

    for tx in rows:
        _apply_annotation_payload(db, tx, payload)

    db.commit()
    if payload.refund_status == "auto":
        classify_refunds(db)
    return {"status": "ok", "transaction_ids": transaction_ids, "updated": len(rows)}


def _apply_annotation_payload(db: Session, tx: Transaction, payload: PatchAnnotationRequest) -> TransactionAnnotation:
    annotation = (
        db.query(TransactionAnnotation)
        .filter(TransactionAnnotation.transaction_id == tx.id)
        .first()
    )
    if not annotation:
        annotation = TransactionAnnotation(transaction_id=tx.id)
        db.add(annotation)

    fields_set = payload.model_fields_set

    if "user_category" in fields_set:
        annotation.user_category = payload.user_category or None
    if "merchant_name_override" in fields_set:
        annotation.merchant_name_override = payload.merchant_name_override or None
    if "notes" in fields_set:
        annotation.notes = payload.notes or None
    if payload.reviewed is not None:
        annotation.reviewed = payload.reviewed
    if payload.payment_kind:
        if payload.payment_kind != "auto":
            if (tx.pending or tx.id in active_duplicate_ids(db)
                    or not db.query(Transaction).outerjoin(
                        TransactionAnnotation, TransactionAnnotation.transaction_id == Transaction.id
                    ).filter(Transaction.id == tx.id, card_signal() | weak_payment()).first()
                    or annotation.refund_status in ("likely", "confirmed")):
                raise HTTPException(409, "Payment evidence changed. Refresh and review again.")
            pair = db.query(TransferPair).filter(or_(TransferPair.txn_in_id == tx.id,
                                                   TransferPair.txn_out_id == tx.id)).first()
            if pair and pair.confirmed:
                raise HTTPException(409, "Unpair the transfer first")
            if pair:
                db.delete(pair)
        annotation.payment_kind = None if payload.payment_kind == "auto" else payload.payment_kind
    if payload.refund_status == "confirmed" and tx.amount >= 0:
        raise HTTPException(409, "Only incoming transactions can be refunds")
    if annotation.payment_kind and payload.refund_status == "confirmed":
        raise HTTPException(409, "Reset payment treatment before confirming a refund")
    if payload.refund_status == "confirmed" and db.query(TransferPair).filter(
        TransferPair.confirmed.is_(True),
        or_(TransferPair.txn_in_id == tx.id, TransferPair.txn_out_id == tx.id)
    ).first():
        raise HTTPException(409, "Unpair the transfer before recording a refund")
    if payload.refund_status is not None:
        if payload.refund_status == "auto":
            annotation.refund_status = None
            annotation.refund_match_transaction_id = None
            annotation.refund_reason = None
        else:
            annotation.refund_status = payload.refund_status
            annotation.refund_match_transaction_id = None
            annotation.refund_reason = "Manual classification"

    if tx.txn_hash is not None:
        account = db.query(Account).filter(Account.id == tx.account_id).first()
        fingerprint = (
            db.query(AnnotationFingerprint)
            .filter(
                AnnotationFingerprint.txn_hash == tx.txn_hash,
                AnnotationFingerprint.txn_occurrence == tx.txn_occurrence,
            )
            .first()
        )
        if not fingerprint:
            fingerprint = AnnotationFingerprint(
                txn_hash=tx.txn_hash,
                txn_occurrence=tx.txn_occurrence,
                account_mask=account.mask if account else None,
                txn_date=tx.date,
                amount=tx.amount,
                name=tx.name,
                source_transaction_id=tx.id,
            )
            db.add(fingerprint)

        fingerprint.user_category = annotation.user_category
        fingerprint.merchant_name_override = annotation.merchant_name_override
        fingerprint.notes = annotation.notes
        fingerprint.reviewed = annotation.reviewed
        fingerprint.is_transfer_override = annotation.is_transfer_override
        if "refund_status" in fields_set:
            fingerprint.refund_status = annotation.refund_status
        fingerprint.source_transaction_id = tx.id
        fingerprint.applied_transaction_id = tx.id
        fingerprint.applied_at = utcnow()

    return annotation


@router.get("/annotations/fingerprints")
def list_annotation_fingerprints(
    unapplied_only: bool = Query(False),
    db: Session = Depends(get_db),
):
    q = db.query(AnnotationFingerprint)
    if unapplied_only:
        # "Unapplied" means no *live* transaction carries it. A fingerprint whose
        # transaction was deleted still holds that id, so a bare IS NULL check
        # would keep hiding annotations that no longer apply to anything —
        # exactly the ones this endpoint exists to surface after a re-link.
        q = q.filter(
            or_(
                AnnotationFingerprint.applied_transaction_id.is_(None),
                ~AnnotationFingerprint.applied_transaction_id.in_(select(Transaction.id)),
            )
        )
    rows = q.order_by(AnnotationFingerprint.updated_at.desc()).all()
    return [
        {
            "id": f.id,
            "txn_hash": f.txn_hash,
            "txn_occurrence": f.txn_occurrence,
            "account_mask": f.account_mask,
            "txn_date": f.txn_date,
            "amount": f.amount,
            "name": f.name,
            "user_category": f.user_category,
            "merchant_name_override": f.merchant_name_override,
            "notes": f.notes,
            "reviewed": f.reviewed,
            "is_transfer_override": f.is_transfer_override,
            "refund_status": f.refund_status,
            "source_transaction_id": f.source_transaction_id,
            "applied_transaction_id": f.applied_transaction_id,
            "updated_at": f.updated_at,
            "applied_at": f.applied_at,
        }
        for f in rows
    ]


@router.patch("/accounts/{account_id}")
def patch_account(account_id: int, payload: PatchAccountRequest, db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="account not found")
    if payload.nickname is not None:
        account.nickname = payload.nickname or None
    db.commit()
    return {"status": "ok", "account_id": account_id}


def _serialize_rule(rule: CategoryRule) -> dict:
    return {
        "id": rule.id,
        "rank": rule.rank,
        "enabled": rule.enabled,
        "description_regex": rule.description_regex,
        "account_name_regex": rule.account_name_regex,
        "min_amount": float(rule.min_amount) if rule.min_amount is not None else None,
        "max_amount": float(rule.max_amount) if rule.max_amount is not None else None,
        "assigned_category": rule.assigned_category,
        "name": rule.name,
        "created_at": rule.created_at.isoformat(),
        "updated_at": rule.updated_at.isoformat(),
    }


def _compiled_regex(pattern: str | None):
    if not pattern:
        return None
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        raise HTTPException(status_code=400, detail=f"invalid regex '{pattern}': {e}")


def _rule_like(rule):
    """Adapt a rule dict (preview drafts) to the attribute-based RuleLike the
    category_resolver expects. ORM CategoryRule instances pass through unchanged."""
    if isinstance(rule, dict):
        return SimpleNamespace(
            id=rule.get("id"),
            rank=rule.get("rank") or 0,
            enabled=bool(rule.get("enabled", True)),
            description_regex=rule.get("description_regex"),
            account_name_regex=rule.get("account_name_regex"),
            min_amount=rule.get("min_amount"),
            max_amount=rule.get("max_amount"),
            assigned_category=rule.get("assigned_category"),
        )
    return rule


def _scoped_transactions_query(db: Session, scope):
    q = db.query(Transaction, Account, TransactionAnnotation).join(Account, Account.id == Transaction.account_id).outerjoin(
        TransactionAnnotation,
        TransactionAnnotation.transaction_id == Transaction.id,
    )

    q = spending_activity(q)
    if scope.start_date:
        q = q.filter(Transaction.date >= scope.start_date)
    if scope.end_date:
        q = q.filter(Transaction.date <= scope.end_date)
    if scope.account_ids:
        q = q.filter(Transaction.account_id.in_(scope.account_ids))
    if scope.item_ids:
        q = q.filter(Transaction.item_id.in_(scope.item_ids))
    if not scope.include_pending:
        q = q.filter(Transaction.pending == False)  # noqa: E712

    return q.order_by(Transaction.id.asc())


def _scoped_transactions(db: Session, scope):
    return _scoped_transactions_query(db, scope).all()


def _iter_scoped_transaction_batches(db: Session, scope, batch_size: int):
    base_query = _scoped_transactions_query(db, scope)
    last_tx_id: int | None = None
    while True:
        query = base_query
        if last_tx_id is not None:
            query = query.filter(Transaction.id > last_tx_id)
        batch = query.limit(batch_size).all()
        if not batch:
            break
        last_tx_id = batch[-1][0].id
        yield batch


def _current_effective(tx, annotation) -> str:
    """Effective category from the *stored* state (existing annotation), no re-evaluation."""
    return resolve_effective_category(tx, annotation, rule_match=None).category


def _simulated_effective(tx, annotation, rule_match) -> str:
    """Effective category if the rule stack were applied now. A manual user_category
    still wins; otherwise the freshly matched rule (or Plaid fallback) decides."""
    sim_annotation = annotation if (annotation and annotation.user_category) else None
    return resolve_effective_category(tx, sim_annotation, rule_match=rule_match).category


@router.get("/category-rules")
def list_category_rules(db: Session = Depends(get_db)):
    rules = db.query(CategoryRule).order_by(CategoryRule.rank.asc(), CategoryRule.id.asc()).all()
    return {"items": [_serialize_rule(rule) for rule in rules]}


@router.post("/category-rules")
def create_category_rule(payload: CategoryRuleCreateRequest, db: Session = Depends(get_db)):
    rule = CategoryRule(
        rank=payload.rank,
        enabled=payload.enabled,
        description_regex=payload.description_regex,
        account_name_regex=payload.account_name_regex,
        min_amount=payload.min_amount,
        max_amount=payload.max_amount,
        assigned_category=payload.assigned_category,
        name=payload.name,
    )
    _compiled_regex(rule.description_regex)
    _compiled_regex(rule.account_name_regex)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _serialize_rule(rule)


@router.patch("/category-rules/{rule_id}")
def patch_category_rule(rule_id: int, payload: CategoryRulePatchRequest, db: Session = Depends(get_db)):
    rule = db.get(CategoryRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="rule not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(rule, key, value)

    _compiled_regex(rule.description_regex)
    _compiled_regex(rule.account_name_regex)
    db.commit()
    db.refresh(rule)
    return _serialize_rule(rule)


@router.delete("/category-rules/{rule_id}")
def delete_category_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(CategoryRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="rule not found")
    db.delete(rule)
    db.commit()
    return {"status": "deleted", "id": rule_id}


@router.post("/category-rules/preview")
def preview_category_rules(payload: CategoryRulePreviewRequest, db: Session = Depends(get_db)):
    base_rules = db.query(CategoryRule).order_by(CategoryRule.rank.asc(), CategoryRule.id.asc()).all()

    draft_rule_payload = payload.draft_rule.model_dump() if payload.draft_rule else None
    if payload.rule_id and not draft_rule_payload:
        existing = db.get(CategoryRule, payload.rule_id)
        if not existing:
            raise HTTPException(status_code=404, detail="rule not found")
        draft_rule_payload = {
            "id": existing.id,
            "rank": existing.rank,
            "enabled": existing.enabled,
            "description_regex": existing.description_regex,
            "account_name_regex": existing.account_name_regex,
            "min_amount": existing.min_amount,
            "max_amount": existing.max_amount,
            "assigned_category": existing.assigned_category,
        }

    merged_rules: list[CategoryRule | dict] = []
    replaced = False
    for rule in base_rules:
        if draft_rule_payload and payload.rule_id and rule.id == payload.rule_id:
            merged_rules.append({**draft_rule_payload, "id": rule.id})
            replaced = True
        else:
            merged_rules.append(rule)

    if draft_rule_payload and (not payload.rule_id or not replaced):
        merged_rules.append({**draft_rule_payload, "id": payload.rule_id})

    try:
        compiled_rules = compile_rules([_rule_like(r) for r in merged_rules])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    rows = _scoped_transactions(db, payload.scope)

    changed = []
    for tx, account, annotation in rows:
        match = find_first_matching_rule(compiled_rules, tx=tx, account=account)
        current = _current_effective(tx, annotation)
        simulated = _simulated_effective(tx, annotation, match)
        if current != simulated:
            changed.append((tx, current, simulated, match.rule_id if match else None))

    sample = [
        {
            "transaction_id": tx.id,
            "date": str(tx.date),
            "amount": round(float(tx.amount), 2),
            "name": tx.name,
            "current_effective_category": current,
            "simulated_effective_category": simulated,
            "rule_id": rule_id,
        }
        for tx, current, simulated, rule_id in changed[: payload.sample_limit]
    ]

    return {
        "total_scanned": len(rows),
        "would_change_count": len(changed),
        "samples": sample,
    }


@router.post("/category-rules/apply")
def apply_category_rules(payload: CategoryRuleApplyRequest, db: Session = Depends(get_db)):
    run_started = time.perf_counter()
    now = utcnow()
    rules = (
        db.query(CategoryRule)
        .filter(CategoryRule.enabled == True)  # noqa: E712
        .order_by(CategoryRule.rank.asc(), CategoryRule.id.asc())
        .all()
    )
    try:
        compiled_rules = compile_rules([_rule_like(rule) for rule in rules])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    scanned = 0
    matched = 0
    changed = 0
    skipped_manual = 0
    updated_count = 0
    event_count = 0

    for batch in _iter_scoped_transaction_batches(db, payload.scope, payload.batch_size):
        annotation_inserts = []
        annotation_updates = []
        event_inserts = []

        for tx, account, annotation in batch:
            scanned += 1

            if annotation and annotation.user_category:
                skipped_manual += 1
                continue

            matched_rule = find_first_matching_rule(compiled_rules, tx=tx, account=account)
            if matched_rule:
                matched += 1

            current_effective = _current_effective(tx, annotation)
            simulated_effective = _simulated_effective(tx, annotation, matched_rule)
            effective_changed = current_effective != simulated_effective
            if effective_changed:
                changed += 1

            if payload.dry_run:
                continue

            matched_category = matched_rule.category if matched_rule else None
            matched_rule_id = matched_rule.rule_id if matched_rule else None

            if annotation:
                annotation_updates.append(
                    {
                        "id": annotation.id,
                        "rule_category": matched_category,
                        "rule_id": matched_rule_id,
                        "rule_evaluated_at": now,
                    }
                )
            else:
                annotation_inserts.append(
                    {
                        "transaction_id": tx.id,
                        "rule_category": matched_category,
                        "rule_id": matched_rule_id,
                        "rule_evaluated_at": now,
                    }
                )

            if effective_changed:
                event_inserts.append(
                    {
                        "transaction_id": tx.id,
                        "old_effective_category": current_effective,
                        "new_effective_category": simulated_effective,
                        "source": "rule_apply",
                        "rule_id": matched_rule_id,
                        "changed_at": now,
                        "metadata_json": json.dumps({"dry_run": False}),
                    }
                )

        if not payload.dry_run:
            if annotation_inserts:
                db.bulk_insert_mappings(TransactionAnnotation, annotation_inserts)
            if annotation_updates:
                db.bulk_update_mappings(TransactionAnnotation, annotation_updates)
            if event_inserts:
                db.bulk_insert_mappings(CategoryDecisionEvent, event_inserts)
            db.flush()
            updated_count += len(annotation_inserts) + len(annotation_updates)
            event_count += len(event_inserts)

    if not payload.dry_run:
        db.commit()

    duration_ms = int((time.perf_counter() - run_started) * 1000)
    run_summary = {
        "scanned": scanned,
        "matched": matched,
        "changed": changed,
        "skipped_manual": skipped_manual,
        "duration_ms": duration_ms,
    }
    return {
        "dry_run": payload.dry_run,
        "total_scanned": scanned,
        "would_change_count": changed,
        "updated_count": updated_count,
        "event_count": event_count,
        "run_summary": run_summary,
    }


@router.post("/category-rules/recompute-all")
def recompute_all_category_rules(payload: CategoryRuleRecomputeRequest, db: Session = Depends(get_db)):
    apply_payload = CategoryRuleApplyRequest(
        dry_run=False,
        batch_size=payload.batch_size,
        scope={"include_pending": payload.include_pending},
    )
    return apply_category_rules(apply_payload, db)


def _apply_transfer_exclusion(q, include_transfers: bool):
    """Filter out transactions participating in a confirmed TransferPair.

    A transfer is a *matched pair* across two covered accounts — that is the only
    thing that can double-count money as both income and expense. An automatic
    candidate is evidence for review, not an accounting conclusion, so it stays
    in realized totals until the user confirms it. The legacy
    one-sided `is_transfer_override` flag is deliberately no longer honored: it
    removed single transactions from every analytic with no counterparty, could
    not be set or cleared through any API, and survived re-sync via annotation
    fingerprints, so anything carrying it was silently and permanently missing
    from spend and income.
    """
    q = spending_activity(q)
    return q if include_transfers else exclude_confirmed_transfers(q)


def _is_refund_expr():
    return is_refund()


def _apply_account_filter(q, account_ids: list[int] | None):
    if account_ids:
        q = q.filter(Transaction.account_id.in_(account_ids))
    return q


@router.post("/refunds/detect")
def refunds_detect(db: Session = Depends(get_db)):
    return classify_refunds(db)


@router.get("/analytics/monthly-spend")
def monthly_spend(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    include_transfers: bool = Query(default=False),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    reporting_scope(db, start_date, end_date, include_transfers=include_transfers, account_ids=account_ids)
    month_col = func.strftime("%Y-%m", Transaction.date).label("month")
    q = (
        db.query(
            month_col,
            func.sum(expense_amount()),
        )
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
    )
    q = posted_activity(q, include_transfers=include_transfers)
    q = _apply_account_filter(q, account_ids)
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)
    rows = q.group_by(month_col).order_by(month_col).all()
    return [{"month": month, "spend": round(float(total or 0), 2)} for month, total in rows]


@router.get("/analytics/category-spend")
def category_spend(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    include_transfers: bool = Query(default=False),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    reporting_scope(db, start_date, end_date, include_transfers=include_transfers, account_ids=account_ids)
    effective_category = _effective_category_expr().label("category")
    q = (
        db.query(
            effective_category,
            func.sum(expense_amount()),
        )
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
    )
    q = posted_activity(q, include_transfers=include_transfers)
    q = _apply_account_filter(q, account_ids)
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)
    rows = q.group_by(effective_category).order_by(effective_category).all()
    return [{"category": c, "spend": round(float(total or 0), 2)} for c, total in rows]


@router.get("/analytics/cashflow-trend")
def cashflow_trend(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    include_transfers: bool = Query(default=False),
    granularity: Literal["daily", "monthly"] = "monthly",
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    reporting_scope(db, start_date, end_date, include_transfers=include_transfers, account_ids=account_ids)
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="From date must precede To date")
    if granularity == "daily" and (not start_date or not end_date or (end_date - start_date).days > 3660):
        raise HTTPException(status_code=422, detail="Daily trend needs a bounded date range")
    daily = granularity == "daily"
    bucket = func.strftime("%Y-%m-%d" if daily else "%Y-%m", Transaction.date).label("period")
    q = db.query(bucket, func.sum(expense_amount()), func.sum(income_amount())).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    q = posted_activity(q, include_transfers=include_transfers)
    q = _apply_account_filter(q, account_ids)
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)
    rows = q.group_by(bucket).order_by(bucket).all()
    totals = {
        period: (round(float(expenses or 0), 2), round(float(income or 0), 2))
        for period, expenses, income in rows
    }
    # For a short selected window, show EVERY calendar day, not just the days
    # on which the bank reported activity. A current month is not one point.
    keys = []
    if daily:
        d = start_date
        while d <= end_date:
            keys.append(d.isoformat())
            d += timedelta(days=1)
    else:
        keys = sorted(totals)
    return [
        {"month": key,
         "expenses": totals.get(key, (0.0, 0.0))[0],
         "income": totals.get(key, (0.0, 0.0))[1],
         "net": round(totals.get(key, (0.0, 0.0))[1] - totals.get(key, (0.0, 0.0))[0], 2)}
        for key in keys
    ]


@router.get("/analytics/accounts-summary")
def accounts_summary(db: Session = Depends(get_db)):
    accounts = db.query(Account).all()
    from app.services.investment_sync import investment_summary
    investment_coverage = investment_summary(db)
    observed = {row['account_id']: row for row in investment_coverage['accounts']}
    def balance(a):
        return observed[a.id]['value'] if a.id in observed else a.current_balance
    def balance_currency(a):
        return observed[a.id]['currency'] if a.id in observed else a.currency
    reporting = currency_reporting(
        balance_currency(a).strip().upper() if balance_currency(a) and balance_currency(a).strip() else None
        for a in accounts if balance(a) is not None
        and a.type in {"depository", "credit", "loan", "investment", "brokerage"}
    )
    by_type: dict[str, list[dict]] = {}
    for a in accounts:
        bal = float(balance(a)) if balance(a) is not None else 0.0
        by_type.setdefault(a.type or "other", []).append({
            "id": a.id,
            "name": a.name,
            "display_name": a.nickname or a.name,
            "nickname": a.nickname,
            "mask": a.mask,
            "subtype": a.subtype,
            "current_balance": (None if balance(a) is None and a.type in {"investment", "brokerage"} else round(bal, 2)),
            "available_balance": round(float(a.available_balance), 2) if a.available_balance is not None else None,
            "currency": balance_currency(a),
            "credit_limit": round(float(a.credit_limit), 2) if a.credit_limit is not None else None,
        })
    assets = sum(x["current_balance"] for kind in ("depository", "investment", "brokerage") for x in by_type.get(kind, []) if x["current_balance"] is not None)
    liabilities = sum(x["current_balance"] for x in by_type.get("credit", []))
    liabilities += sum(x["current_balance"] for x in by_type.get("loan", []))
    missing_investment = any(a.type in {"investment", "brokerage"} and balance(a) is None for a in accounts)
    return {
        "reporting": reporting,
        "assets": None if missing_investment else round(assets, 2),
        "liabilities": round(liabilities, 2),
        "net_worth": None if missing_investment else round(assets - liabilities, 2),
        "groups": by_type,
        # Provider IDs are authoritative for a single link, but two provider
        # IDs can still describe the same real-world account.  Do not guess
        # from weak fields such as name or mask; make this uncertainty visible.
        "coverage": {
            "duplicate_account_coverage": "unverified",
            "history_coverage": "unverified",
            **({"investment_accounts": [
                {key: row[key] for key in ("account_id", "freshness", "coverage", "valuation_status", "observed_at")}
                for row in investment_coverage["accounts"]
            ]} if investment_coverage["accounts"] else {}),
        },
    }


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _prev_month_key(month: str) -> str:
    y, m = (int(x) for x in month.split("-"))
    m -= 1
    if m == 0:
        m, y = 12, y - 1
    return f"{y:04d}-{m:02d}"


def _month_bounds(month: str) -> tuple[date, date]:
    y, m = (int(x) for x in month.split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def _month_label(month: str) -> str:
    y, m = (int(x) for x in month.split("-"))
    return f"{calendar.month_name[m]} {y}"


def _expense_value_case():
    """Compatibility alias for the shared realized-expense expression."""
    return expense_amount()


def _latest_realized_activity_date(db: Session):
    """Latest posted, non-transfer activity used to choose analytic periods."""
    q = db.query(func.max(Transaction.date))
    return posted_activity(q, include_transfers=False).scalar()


def _project_month(month: str, total: float) -> float:
    """Straight-line projection for the in-progress current month; else unchanged."""
    today = date.today()
    y, m = (int(x) for x in month.split("-"))
    days_in_month = calendar.monthrange(y, m)[1]
    if y == today.year and m == today.month and today.day:
        return round(total / today.day * days_in_month, 2)
    return round(total, 2)


def _merge_comparison(current: dict[str, float], previous: dict[str, float]) -> list[dict]:
    rows = [
        {
            "category": cat,
            "current": round(current.get(cat, 0.0), 2),
            "previous": round(previous.get(cat, 0.0), 2),
        }
        for cat in (set(current) | set(previous))
    ]
    rows.sort(key=lambda r: r["current"], reverse=True)
    return rows


def _explicit_comparison_bounds(start_date, end_date, compare_start_date, compare_end_date):
    """Validate optional inclusive date windows. A custom range may have no prior."""
    if start_date is None and end_date is None:
        if compare_start_date is not None or compare_end_date is not None:
            raise HTTPException(status_code=422, detail="Comparison requires a selected date range")
        return None
    if start_date is None or end_date is None or start_date > end_date:
        raise HTTPException(status_code=422, detail="Both From and To must be valid and ordered")
    if (end_date - start_date).days > 3660:
        raise HTTPException(status_code=422, detail="Date window exceeds ten years")
    if (compare_start_date is None) != (compare_end_date is None):
        raise HTTPException(status_code=422, detail="Both comparison boundaries are required")
    if compare_start_date is not None and compare_start_date > compare_end_date:
        raise HTTPException(status_code=422, detail="Invalid comparison window")
    return (start_date, end_date, compare_start_date or start_date, compare_end_date or end_date)


@router.get("/analytics/overview")
def analytics_overview(
    db: Session = Depends(get_db),
    reporting_date: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    compare_start_date: date | None = Query(default=None),
    compare_end_date: date | None = Query(default=None),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    """One-shot summary for the mobile Overview screen (KPIs + needs-attention)."""
    accounts = accounts_summary(db)
    as_of = reporting_date if isinstance(reporting_date, date) else date.today()
    explicit = _explicit_comparison_bounds(start_date, end_date, compare_start_date, compare_end_date)
    bounds = explicit or comparison_bounds(as_of)
    start, end, previous_start, previous_end = bounds
    reporting = comparison_reporting(db, bounds, account_ids=account_ids)
    if explicit and compare_start_date is None:
        reporting["comparison_available"] = False
        reporting["comparison_qualification"] = "No comparison selected."
    current_rows = cashflow_trend(db, start, end, include_transfers=False, account_ids=account_ids)
    prior_rows = cashflow_trend(db, previous_start, previous_end, include_transfers=False, account_ids=account_ids) if not explicit or compare_start_date else []
    cur = {key: round(sum(r[key] for r in current_rows), 2) for key in ("expenses", "income", "net")}
    pre = {key: round(sum(r[key] for r in prior_rows), 2) for key in ("expenses", "income", "net")}

    # Counted over transactions, not annotations: an annotation whose transaction
    # is gone is invisible everywhere else, so counting it here would advertise
    # rows the Transactions screen can never show.
    likely_refunds_q = (
        db.query(func.count(Transaction.id))
        .join(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
        .filter(TransactionAnnotation.refund_status == "likely")
    )
    likely_refunds = _apply_account_filter(spending_activity(likely_refunds_q), account_ids).scalar() or 0
    transfer_pending = (
        _scope_pairs(db.query(func.count(TransferPair.id)), account_ids)
        .filter(TransferPair.confirmed == False, spending_transfer_predicate(TransferPair))  # noqa: E712
        .scalar()
    ) or 0

    unreviewed_q = db.query(func.count(Transaction.id)).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    unreviewed_q = _apply_transfer_exclusion(unreviewed_q, include_transfers=False)
    unreviewed_q = _apply_account_filter(unreviewed_q, account_ids)
    unreviewed = unreviewed_q.filter(
        or_(
            TransactionAnnotation.reviewed.is_(None),
            TransactionAnnotation.reviewed == False,  # noqa: E712
        )
    ).scalar() or 0

    uncategorized_q = db.query(func.count(Transaction.id)).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    uncategorized = _apply_transfer_exclusion(_apply_account_filter(uncategorized_q, account_ids), include_transfers=False).filter(
        func.lower(_effective_category_expr()) == "uncategorized"
    ).scalar() or 0

    return {
        "reporting": reporting,
        "balance_reporting": accounts["reporting"],
        "as_of_date": str(as_of),
        "net_worth": accounts["net_worth"],
        "assets": accounts["assets"],
        "liabilities": accounts["liabilities"],
        "month_spend": cur.get("expenses", 0.0),
        "previous_month_spend": pre.get("expenses", 0.0),
        "month_income": cur.get("income", 0.0),
        "previous_month_income": pre.get("income", 0.0),
        "net_cashflow": cur.get("net", 0.0),
        "previous_net_cashflow": pre.get("net", 0.0),
        "needs_attention": {
            "unreviewed_transactions": int(unreviewed),
            "uncategorized_transactions": int(uncategorized),
            "likely_refunds": int(likely_refunds),
            "transfer_pairs_pending": int(transfer_pending),
        },
    }


@router.get("/analytics/spending-summary")
def analytics_spending_summary(
    db: Session = Depends(get_db),
    granularity: str = Query(default="monthly"),
    reporting_date: date | None = Query(default=None),
    window: Literal["calendar", "rolling"] = Query(default="calendar"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    compare_start_date: date | None = Query(default=None),
    compare_end_date: date | None = Query(default=None),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    """Period spend total, comparison, projection, top driver, and per-category diff."""
    as_of = reporting_date if isinstance(reporting_date, date) else date.today()
    explicit = _explicit_comparison_bounds(start_date, end_date, compare_start_date, compare_end_date)
    bounds = explicit or comparison_bounds(as_of, granularity, window)
    cur_start, cur_end, prev_start, prev_end = bounds
    reporting = comparison_reporting(db, bounds, account_ids=account_ids)
    if explicit and compare_start_date is None:
        reporting["comparison_available"] = False
        reporting["comparison_qualification"] = "No comparison selected."
    cur_cats = {r["category"]: r["spend"] for r in category_spend(db, cur_start, cur_end, include_transfers=False, account_ids=account_ids)}
    prev_cats = ({r["category"]: r["spend"] for r in category_spend(db, prev_start, prev_end, include_transfers=False, account_ids=account_ids)}
                 if not explicit or compare_start_date else {})
    total = round(sum(cur_cats.values()), 2)
    previous_total = round(sum(prev_cats.values()), 2)
    elapsed_days = (cur_end - cur_start).days + 1
    full_end = date(as_of.year, 12, 31) if granularity == "yearly" else _month_bounds(_month_key(as_of))[1]
    full_days = (full_end - cur_start).days + 1
    projection = round(total / elapsed_days * full_days, 2)
    period_label = f"{as_of.year} YTD through {as_of.isoformat()}" if granularity == "yearly" else f"{_month_label(_month_key(as_of))} through {as_of.isoformat()}"
    reporting["projection_qualification"] = "Straight-line estimate from recorded activity, not observed spend; coverage is unverified."

    if explicit:
        projection = total
        period_label = f"{cur_start.isoformat()} through {cur_end.isoformat()}"
        reporting["projection_qualification"] = "Explicit selected range; no projection applied."
    elif window == "rolling":
        projection = total
        period_label = f"Last {elapsed_days} days through {as_of.isoformat()}"
        reporting["projection_qualification"] = "Complete rolling window; no projection applied."

    comparison = _merge_comparison(cur_cats, prev_cats)
    top_driver = None
    if comparison and reporting["comparison_available"]:
        top = comparison[0]
        top_driver = {"category": top["category"], "amount": round(top["current"] - top["previous"], 2)}
    change_pct = round((total - previous_total) / abs(previous_total) * 100, 2) if previous_total and reporting["comparison_available"] else None

    return {
        "reporting": reporting,
        "period_label": period_label,
        "total": total,
        "daily_average": round(total / elapsed_days, 2),
        "previous_total": previous_total,
        "change": round(total - previous_total, 2) if reporting["comparison_available"] else None,
        "change_pct": change_pct,
        "projection": projection,
        "top_driver": top_driver,
        "category_comparison": comparison,
    }


def _daily_expense(
    db: Session, start: date, end: date, bucket: str, account_ids: list[int] | None = None
) -> dict[int, float]:
    """Sum expense per day-of-month ('%d') or per month-of-year ('%m') in [start, end]."""
    reporting_scope(db, start, end, account_ids=account_ids)
    bucket_col = func.strftime(bucket, Transaction.date)
    q = db.query(bucket_col, func.sum(_expense_value_case())).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    q = posted_activity(q, include_transfers=False)
    q = _apply_account_filter(q, account_ids)
    q = q.filter(Transaction.date >= start, Transaction.date <= end)
    rows = q.group_by(bucket_col).all()
    return {int(b): float(total or 0) for b, total in rows if b is not None}


def _cumulative(daily: dict[int, float], length: int) -> list[float | None]:
    """Running total over 1..length; None once past the last bucket that had data."""
    if not daily:
        return [None] * length
    last = max(daily)
    out: list[float | None] = []
    running = 0.0
    for i in range(1, length + 1):
        running += daily.get(i, 0.0)
        out.append(round(running, 2) if i <= last else None)
    return out


@router.get("/analytics/cumulative-spend")
def analytics_cumulative_spend(
    db: Session = Depends(get_db),
    granularity: str = Query(default="monthly"),
    reporting_date: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    compare_start_date: date | None = Query(default=None),
    compare_end_date: date | None = Query(default=None),
    compare2_start_date: date | None = Query(default=None),
    compare2_end_date: date | None = Query(default=None),
    compare3_start_date: date | None = Query(default=None),
    compare3_end_date: date | None = Query(default=None),
    alignment: Literal["ordinal", "calendar-month", "calendar-year"] = Query(default="ordinal"),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    """Date-aligned cumulative pace using explicit comparison bounds for 0–3 past windows."""
    anchor = reporting_date if isinstance(reporting_date, date) else date.today()
    explicit = _explicit_comparison_bounds(start_date, end_date, compare_start_date, compare_end_date)
    if explicit:
        start, end, prior_start, prior_end = explicit
        if (compare2_start_date is None) != (compare2_end_date is None) or (
            (compare3_start_date is None) != (compare3_end_date is None)
        ):
            raise HTTPException(status_code=422, detail="Comparison window must have both dates")
        if compare3_start_date and not compare2_start_date:
            raise HTTPException(status_code=422, detail="Comparison windows must be sequential")
        if compare2_start_date and not compare_start_date:
            raise HTTPException(status_code=422, detail="Comparison windows must be sequential")
        windows = [(start, end)]
        if compare_start_date:
            windows.append((prior_start, prior_end))
        if compare2_start_date:
            windows.append((compare2_start_date, compare2_end_date))
        if compare3_start_date:
            windows.append((compare3_start_date, compare3_end_date))
        for begin, finish in windows:
            if begin > finish or (finish - begin).days > 3660:
                raise HTTPException(status_code=422, detail="Invalid comparison period")
        def daily_values(a, b):
            reporting_scope(db, a, b, account_ids=account_ids)
            day_col = func.strftime("%Y-%m-%d", Transaction.date)
            q = db.query(day_col, func.sum(expense_amount())).outerjoin(
                TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
            )
            q = posted_activity(q, include_transfers=False)
            q = _apply_account_filter(q, account_ids)
            rows = q.filter(Transaction.date >= a, Transaction.date <= b).group_by(day_col).all()
            return {key: round(float(amount or 0), 2) for key, amount in rows}

        day_maps = [daily_values(begin, finish) for begin, finish in windows]
        # Keep complete historical windows, but do not imply current-period
        # observations after the latest posted activity in the selected accounts.
        current_data_end = max(day_maps[0], default="")
        prefixes = []
        for (begin, finish), amounts in zip(windows, day_maps):
            running = 0.0
            prefix = {}
            day = begin
            while day <= finish:
                running = round(running + amounts.get(day.isoformat(), 0.0), 2)
                prefix[day.isoformat()] = running
                day += timedelta(days=1)
            prefixes.append(prefix)

        result = []
        length = (end - start).days + 1
        if alignment == "calendar-month":
            length = max(calendar.monthrange(begin.year, begin.month)[1] for begin, _ in windows)
        elif alignment == "calendar-year":
            # Extend to the latest comparison month/day on the current year's axis.
            # Mapping dates (not elapsed-day counts) avoids leap-year drift.
            length = max(length, max((date(start.year, finish.month, min(
                finish.day, calendar.monthrange(start.year, finish.month)[1]
            )) - start).days + 1 for _, finish in windows))
        for i in range(length):
            current_day = start + timedelta(days=i)
            point = {"x": i + 1, "date": current_day.isoformat() if current_day <= end else None}
            for j, name in enumerate(("current", "previous1", "previous2", "previous3")):
                if j >= len(windows):
                    point[name] = None
                    continue
                begin, finish = windows[j]
                day = begin + timedelta(days=i)
                if j and alignment == "calendar-year":
                    # Leap years: Mar 1 must align to Mar 1, not Feb 29.
                    matched_day = min(current_day.day, calendar.monthrange(begin.year, current_day.month)[1])
                    day = date(begin.year, current_day.month, matched_day)
                elif j and alignment == "calendar-month":
                    # A prior February has no 29th/30th/31st; don't duplicate Feb 28.
                    if start.day + i > calendar.monthrange(begin.year, begin.month)[1]:
                        point[name] = None
                        continue
                    day = date(begin.year, begin.month, start.day + i)
                if (day < begin or day > finish or not day_maps[j]
                        or (j == 0 and day.isoformat() > current_data_end)):
                    point[name] = None
                else:
                    point[name] = prefixes[j][day.isoformat()]
            result.append(point)
        return result
    keys = ("current", "previous1", "previous2", "previous3")

    if granularity == "yearly":
        years = [anchor.year - i for i in range(4)]
        series = [
            _cumulative(_daily_expense(db, date(y, 1, 1), anchor if y == anchor.year else date(y, 12, 31), "%m", account_ids=account_ids), 12)
            for y in years
        ]
        length = 12
    else:
        months = [_month_key(anchor)]
        for _ in range(3):
            months.append(_prev_month_key(months[-1]))
        anchor_month = _month_key(anchor)
        length = calendar.monthrange(int(anchor_month[:4]), int(anchor_month[5:7]))[1]
        series = []
        for mkey in months:
            start, end = _month_bounds(mkey)
            if mkey == anchor_month:
                end = anchor
            series.append(_cumulative(_daily_expense(db, start, end, "%d", account_ids=account_ids), length))

    return [
        {"x": i + 1, **{key: series[j][i] for j, key in enumerate(keys)}}
        for i in range(length)
    ]


@router.get("/analytics/recurring")
def analytics_recurring(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    status: str | None = Query(default=None, description="Filter to 'active' or 'inactive'"),
    min_monthly: float = Query(default=0.0, ge=0.0),
):
    """Detect subscriptions / recurring payments from expense history.

    Transfers and refunds are excluded (only positive expense-side transactions
    are considered). Detection is deterministic — see
    app/services/recurring_detector.py."""
    reporting = reporting_scope(db, start_date, end_date, expense_only=True)
    effective_merchant = _effective_merchant_expr()
    effective_category = _effective_category_expr()
    q = (
        db.query(Transaction, effective_merchant, effective_category)
        .join(Account, Account.id == Transaction.account_id)
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
        .filter(expense_amount() > 0)
    )
    q = posted_activity(q, include_transfers=False)
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)

    txns = [
        SimpleNamespace(
            id=t.id,
            date=t.date,
            amount=float(t.amount),
            name=t.name,
            merchant_name=merchant,
            account_id=t.account_id,
            category=category,
        )
        for (t, merchant, category) in q.all()
    ]

    series = detect_recurring(txns)
    overrides = {o.merchant_key: o.status for o in db.query(RecurringOverride).all()}

    def _effective_status(s) -> str:
        manual = overrides.get(s.merchant_key)
        if manual == "canceled":
            return "inactive"
        if manual == "kept":
            return "active"
        return s.status

    # Enrich every series (effective status + manual override) before filtering,
    # so the summary reflects the whole portfolio regardless of the status filter.
    enriched = [(s, _effective_status(s), overrides.get(s.merchant_key)) for s in series]

    active_monthly = round(sum(s.monthly_estimate for s, eff, _ in enriched if eff == "active"), 2)
    active_annual = round(sum(s.annual_estimate for s, eff, _ in enriched if eff == "active"), 2)
    active_count = sum(1 for _, eff, _ in enriched if eff == "active")

    filtered = enriched
    if status in {"active", "inactive"}:
        filtered = [e for e in filtered if e[1] == status]
    if min_monthly > 0:
        filtered = [e for e in filtered if e[0].monthly_estimate >= min_monthly]

    items = [
        {
            "merchant_key": s.merchant_key,
            "merchant_label": s.merchant_label,
            # Drilldown query for GET /transactions?q= — clients must use this
            # rather than merchant_label, which can carry a per-transaction
            # suffix that would narrow the search to one row.
            "search_query": s.search_query,
            "cadence": s.cadence,
            "occurrences": s.occurrences,
            "average_amount": s.average_amount,
            "min_amount": s.min_amount,
            "max_amount": s.max_amount,
            "amount_consistent": s.amount_consistent,
            "first_date": str(s.first_date),
            "last_date": str(s.last_date),
            "next_expected_date": str(s.next_expected_date),
            "median_interval_days": s.median_interval_days,
            "monthly_estimate": s.monthly_estimate,
            "annual_estimate": s.annual_estimate,
            "status": eff,
            "auto_status": s.status,
            "manual_status": manual,
            "category": s.category,
            "account_ids": s.account_ids,
            "sample_transaction_ids": s.sample_transaction_ids,
        }
        for s, eff, manual in filtered
    ]
    return {
        "items": items,
        "reporting": reporting,
        "summary": {
            "count": len(items),
            "active_count": active_count,
            "active_monthly_estimate": active_monthly,
            "active_annual_estimate": active_annual,
        },
    }


@router.post("/analytics/recurring/{merchant_key}/status")
def set_recurring_status(
    merchant_key: str,
    payload: RecurringStatusRequest,
    db: Session = Depends(get_db),
):
    """Manually override a recurring series' status (persisted, keyed by merchant).

    'auto' clears the override; 'kept' forces active; 'canceled' forces inactive."""
    row = (
        db.query(RecurringOverride)
        .filter(RecurringOverride.merchant_key == merchant_key)
        .first()
    )
    if payload.status == "auto":
        if row:
            db.delete(row)
            db.commit()
        return {"merchant_key": merchant_key, "manual_status": None}

    if row:
        row.status = payload.status
    else:
        db.add(RecurringOverride(merchant_key=merchant_key, status=payload.status))
    db.commit()
    return {"merchant_key": merchant_key, "manual_status": payload.status}


@router.get("/analytics/cashflow-sankey")
def analytics_cashflow_sankey(
    db: Session = Depends(get_db),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    """Income -> top-level category buckets -> categories, plus savings/deficit.

    Buckets are the part of the effective category before the first '/'. Transfers
    are always excluded; refunds net against their expense category rather than
    counting as income (same rule as every other analytics endpoint)."""
    reporting = reporting_scope(db, start_date, end_date)
    effective_category = _effective_category_expr().label("category")
    income_expr = income_amount()
    expense_expr = expense_amount()

    q = (
        db.query(effective_category, func.sum(income_expr), func.sum(expense_expr))
        .outerjoin(TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id)
    )
    q = posted_activity(q, include_transfers=False)
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)
    rows = q.group_by(effective_category).all()

    income = 0.0
    income_by_category: dict[str, float] = {}
    positive_category_totals: dict[str, float] = {}
    refund_credit_categories: dict[str, float] = {}
    for category, income_total, expense_total in rows:
        income_total = float(income_total or 0)
        expense_total = float(expense_total or 0)
        if income_total > 0:
            income_by_category[category] = income_by_category.get(category, 0.0) + income_total
            income += income_total
        if expense_total != 0:
            if expense_total > 0:
                positive_category_totals[category] = expense_total
            elif expense_total < 0:
                # Keep only the residual credit after same-category netting.
                # It is a credit, not income and not the gross refund volume.
                refund_credit_categories[category] = -expense_total

    bucket_categories: dict[str, dict[str, float]] = {}
    bucket_totals: dict[str, float] = {}
    for category, amount in positive_category_totals.items():
        bucket = category.split("/", 1)[0] or "UNCATEGORIZED"
        bucket_totals[bucket] = bucket_totals.get(bucket, 0.0) + amount
        bucket_categories.setdefault(bucket, {})[category] = amount

    positive_net_spend = sum(bucket_totals.values())
    net_refund_credits = sum(refund_credit_categories.values())
    total_spend = positive_net_spend - net_refund_credits
    savings = max(income + net_refund_credits - positive_net_spend, 0.0)
    deficit = max(positive_net_spend - income - net_refund_credits, 0.0)

    income_sources = sorted(
        ({"category": c, "amount": round(a, 2)} for c, a in income_by_category.items()),
        key=lambda r: r["amount"],
        reverse=True,
    )
    buckets = [
        {
            "bucket": bucket,
            "amount": round(bucket_totals[bucket], 2),
            "categories": sorted(
                (
                    {"category": c, "amount": round(a, 2)}
                    for c, a in bucket_categories.get(bucket, {}).items()
                ),
                key=lambda r: r["amount"],
                reverse=True,
            ),
        }
        for bucket in sorted(bucket_totals, key=lambda b: bucket_totals[b], reverse=True)
    ]

    return {
        "reporting": reporting,
        "negative_categories": [
            # Legacy signed field retained for API compatibility. New clients
            # should use net_refund_credit_categories (positive credit values).
            {"category": category, "amount": round(-amount, 2)}
            for category, amount in sorted(refund_credit_categories.items())
        ],
        "net_refund_credits": round(net_refund_credits, 2),
        "net_refund_credit_categories": [
            {"category": category, "amount": round(amount, 2)}
            for category, amount in sorted(refund_credit_categories.items())
        ],
        "positive_net_spend": round(positive_net_spend, 2),
        "sankey_supported": True,
        "visualization_qualification": (
            "Net refund credits are residual category credits after netting; they are not income."
            if net_refund_credits > 0 else None
        ),
        "income": round(income, 2),
        "total_spend": round(total_spend, 2),
        "savings": round(savings, 2),
        "deficit": round(deficit, 2),
        "income_sources": income_sources,
        "buckets": buckets,
    }


@router.get("/analytics/category-movers")
def analytics_category_movers(
    db: Session = Depends(get_db),
    month: str | None = Query(default=None, description="YYYY-MM historical month; defaults to current month-to-date"),
    limit: int = Query(default=12, ge=1, le=50),
    reporting_date: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    compare_start_date: date | None = Query(default=None),
    compare_end_date: date | None = Query(default=None),
):
    """Top categories by absolute change in spend vs the previous month."""
    as_of = reporting_date if isinstance(reporting_date, date) else date.today()
    if isinstance(month, str):
        try:
            as_of = _month_bounds(month)[1]
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="month must be YYYY-MM")
    anchor = _month_key(as_of)
    previous = _prev_month_key(anchor)
    explicit = _explicit_comparison_bounds(start_date, end_date, compare_start_date, compare_end_date)
    bounds = explicit or comparison_bounds(as_of)
    cur_start, cur_end, prev_start, prev_end = bounds
    reporting = comparison_reporting(db, bounds)
    if explicit and compare_start_date is None:
        reporting["comparison_available"] = False
        reporting["comparison_qualification"] = "No comparison selected."
    current = {r["category"]: r["spend"] for r in category_spend(db, cur_start, cur_end, include_transfers=False)}
    previous_totals = ({
        r["category"]: r["spend"] for r in category_spend(db, prev_start, prev_end, include_transfers=False)
    } if not explicit or compare_start_date else {})

    rows = [
        {
            "category": cat,
            "current": round(current.get(cat, 0.0), 2),
            "previous": round(previous_totals.get(cat, 0.0), 2),
            "change": round(current.get(cat, 0.0) - previous_totals.get(cat, 0.0), 2),
        }
        for cat in (set(current) | set(previous_totals))
    ]
    rows.sort(key=lambda r: abs(r["change"]), reverse=True)
    return {
        "reporting": reporting,
        "month": anchor,
        "previous_month": previous,
        "items": rows[:limit],
    }


@router.get("/analytics/spending-day")
def analytics_spending_day(
    db: Session = Depends(get_db),
    selected_date: date = Query(...),
    limit: int = Query(default=5, ge=1, le=20),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    """Top signed spending entries for a timeline point, using the exact ledger expression."""
    reporting_scope(db, selected_date, selected_date, account_ids=account_ids)
    q = db.query(Transaction.id, _effective_merchant_expr(), expense_amount()).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    q = posted_activity(q, include_transfers=False)
    q = _apply_account_filter(q, account_ids)
    q = q.filter(Transaction.date == selected_date)
    rows = [(ident, merchant, round(float(amount or 0), 2))
            for ident, merchant, amount in q.all() if amount != 0]
    total = round(sum(amount for _, _, amount in rows), 2)
    ranked = sorted(rows, key=lambda row: (-row[2], row[0]))
    running = 0.0
    items = []
    for ident, merchant, amount in ranked[:limit]:
        running = round(running + amount, 2)
        items.append({
            "id": ident, "merchant": merchant or "Unknown merchant",
            "amount": amount,
            "percent_of_day": round(100 * amount / total, 1) if total > 0 else None,
            "cumulative_percent": round(100 * running / total, 1) if total > 0 else None,
        })
    return {
        "date": selected_date.isoformat(), "total": total,
        "transaction_count": len(rows), "items": items,
        "qualification": ("Signed net spending includes refunds. Percentages may exceed 100% when "
                          "refunds offset charges; unavailable for zero or negative net spend."),
    }


@router.get("/analytics/timeline-spikes")
def analytics_timeline_spikes(
    db: Session = Depends(get_db),
    start_date: date = Query(...),
    end_date: date = Query(...),
    account_ids: Annotated[list[int] | None, Query()] = None,
):
    """Timeline-only spike annotations; no inference or Sankey behavior changes."""
    if start_date > end_date or (end_date - start_date).days > 3660:
        raise HTTPException(status_code=422, detail="Invalid timeline date window (maximum 3661 days)")
    lookback = start_date - timedelta(days=35)
    reporting_scope(db, lookback, end_date, account_ids=account_ids)
    q = db.query(Transaction.id, Transaction.date, _effective_merchant_expr(), expense_amount()).outerjoin(
        TransactionAnnotation, Transaction.id == TransactionAnnotation.transaction_id
    )
    q = posted_activity(q, include_transfers=False)
    q = _apply_account_filter(q, account_ids)
    q = q.filter(Transaction.date >= lookback, Transaction.date <= end_date)
    rows = [(ident, day, merchant, float(amount)) for ident, day, merchant, amount in q.all() if amount != 0]
    totals = {}
    for _, day, _, amount in rows:
        if start_date <= day <= end_date:
            key = day.isoformat()
            totals[key] = round(totals.get(key, 0.0) + amount, 2)
    days = []
    day = start_date
    while day <= end_date:
        days.append({"date": day.isoformat(), "amount": totals.get(day.isoformat(), 0.0)})
        day += timedelta(days=1)
    return {
        "start_date": str(start_date),
        "end_date": str(end_date),
        "days": days,
        "spikes": detect_spikes(rows, start_date, end_date),
        "qualification": "Recorded posted spending only; historic account coverage is not verified.",
    }


@router.get("/analytics/daily-spend")
def analytics_daily_spend(
    db: Session = Depends(get_db),
    year: int | None = Query(default=None),
):
    """Daily expense totals for one calendar year (refund-netted, transfers excluded)."""
    anchor_year = year or (_latest_realized_activity_date(db) or date.today()).year
    start, end = date(anchor_year, 1, 1), date(anchor_year, 12, 31)
    by_day_of_year = _daily_expense(db, start, end, "%j")

    days = []
    current, day_of_year = start, 1
    while current <= end:
        days.append({"date": str(current), "amount": round(by_day_of_year.get(day_of_year, 0.0), 2)})
        current += timedelta(days=1)
        day_of_year += 1

    available_years = sorted(
        {int(y) for (y,) in db.query(func.strftime("%Y", Transaction.date)).distinct().all() if y},
        reverse=True,
    )

    return {"year": anchor_year, "available_years": available_years, "days": days,
            "reporting": reporting_scope(db, start, end)}


@router.post("/transfers/detect")
def transfers_detect(
    db: Session = Depends(get_db),
    window_days: int = Query(default=3, ge=0, le=14),
    reset_auto: bool = Query(
        default=True,
        description="Rebuild unconfirmed automatic candidates first (keeps confirmed/manual)",
    ),
):
    cleared = transfer_detector.clear_auto_pairs(db, commit=False) if reset_auto else 0
    created = transfer_detector.detect_candidates(db, window_days=window_days, commit=False)
    db.commit()
    return {"cleared": cleared, "created": len(created), "pair_ids": [p.id for p in created]}


def _transfer_side(db: Session, txn_id: int) -> dict:
    """One leg of a pair, with enough account context to be interpretable.

    The account is the whole point of a transfer — showing only the transaction
    description ("PAYMENT THANK YOU") tells you nothing about what moved where.
    """
    txn = db.get(Transaction, txn_id)
    if not txn:
        return {"transaction_id": txn_id, "account_id": None, "account_name": None,
                "account_type": None, "currency": None, "date": None, "name": None, "amount": None}
    account = db.get(Account, txn.account_id)
    account_name = None
    if account:
        account_name = account.nickname or (
            f"{account.name} ··{account.mask}" if account.mask else account.name
        )
    return {
        "transaction_id": txn.id,
        "account_id": txn.account_id,
        "account_name": account_name,
        "account_type": account.type if account else None,
        "currency": account.currency if account else None,
        "date": str(txn.date),
        "name": txn.name,
        "amount": round(float(txn.amount), 2) if txn.amount is not None else None,
    }


def _scope_pairs(query, ids):
    if not ids:
        return query
    visible = select(Transaction.id).where(Transaction.account_id.in_(ids))
    return query.filter(or_(TransferPair.txn_out_id.in_(visible), TransferPair.txn_in_id.in_(visible)))


@router.get("/transfers")
def transfers_list(
    account_ids: Annotated[list[int] | None, Query()] = None,
    db: Session = Depends(get_db),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    confirmed: bool | None = Query(default=None),
):
    """Pairs, newest first. `pending` is a whole-table count, not a page count:
    the client must not derive it by filtering `items`, which is truncated."""
    base = _scope_pairs(db.query(TransferPair), account_ids).filter(spending_transfer_predicate(TransferPair))
    if confirmed is not None:
        base = base.filter(TransferPair.confirmed == confirmed)

    total = base.with_entities(func.count(TransferPair.id)).scalar() or 0
    pending = (
        _scope_pairs(db.query(func.count(TransferPair.id)), account_ids)
        .filter(TransferPair.confirmed == False, spending_transfer_predicate(TransferPair))  # noqa: E712
        .scalar()
    ) or 0
    rows = base.order_by(TransferPair.created_at.desc(), TransferPair.id.desc()).limit(limit).offset(offset).all()
    items = []
    for p in rows:
        out = _transfer_side(db, p.txn_out_id)
        inn = _transfer_side(db, p.txn_in_id)
        gap = None
        if out["date"] and inn["date"]:
            gap = (date.fromisoformat(inn["date"]) - date.fromisoformat(out["date"])).days
        items.append({
            "id": p.id,
            "detected_by": p.detected_by,
            "confirmed": p.confirmed,
            "decision_evidence": json.loads(p.decision_evidence or "{}"),
            "amount": out["amount"],
            "gap_days": gap,
            "out": out,
            "in": inn,
        })
    return {"total": total, "pending": pending, "items": items}


@router.post("/transfers", dependencies=[Depends(current_review)])
def transfers_create(
    payload: TransferCreateRequest,
    remember: bool = False,
    db: Session = Depends(get_db),
):
    try:
        pair = transfer_detector.manual_pair(db, payload.txn_a_id, payload.txn_b_id, remember=remember)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": pair.id, "status": "paired"}


@router.post("/transfers/{pair_id}/confirm", dependencies=[Depends(current_review)])
def transfers_confirm(pair_id: int, remember: bool = False, db: Session = Depends(get_db)):
    pair = db.get(TransferPair, pair_id)
    if not pair:
        raise HTTPException(status_code=404, detail="pair not found")
    try:
        pair = transfer_detector.confirm_pair(db, pair, remember=remember)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": pair.id, "confirmed": True}


@router.delete("/transfers/{pair_id}", dependencies=[Depends(current_review)])
def transfers_delete(pair_id: int, db: Session = Depends(get_db)):
    """Unpair, and remember the rejection.

    Detection re-runs after every sync, so deleting alone would let the same
    false pair reappear immediately — the review queue would be a treadmill.
    """
    pair = db.get(TransferPair, pair_id)
    if not pair:
        raise HTTPException(status_code=404, detail="pair not found")
    transfer_detector.reject_pair(db, pair.txn_out_id, pair.txn_in_id)
    db.delete(pair)
    db.commit()
    return {"status": "unpaired", "remembered": True}


@router.get("/analytics/data-health")
def data_health(db: Session = Depends(get_db)):
    from app.services.data_health import health
    return health(db)


@router.get("/investments/summary")
def investments_summary(start_date: date | None = None, end_date: date | None = None,
                        account_ids: list[int] | None = Query(None), tax_filter: str = 'all',
                        db: Session = Depends(get_db)):
    from app.services.investment_sync import investment_summary
    if (start_date is None) != (end_date is None) or (start_date and start_date > end_date):
        raise HTTPException(status_code=422, detail='investment date bounds must be ordered and supplied together')
    if tax_filter not in {'all', 'taxable', 'tax-deferred', 'roth'}:
        raise HTTPException(status_code=422, detail='unsupported investment tax filter')
    return investment_summary(db, start_date, end_date, account_ids, tax_filter)


@router.get('/investments/activity')
def investments_activity(start_date: date | None = None, end_date: date | None = None,
                         account_ids: list[int] | None = Query(None), tax_filter: str = 'all',
                         trades_only: bool = False, limit: int = Query(50, ge=1, le=200),
                         offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    from app.services.investment_sync import investment_activity_feed
    if (start_date is None) != (end_date is None) or (start_date and start_date > end_date):
        raise HTTPException(422, 'investment date bounds must be ordered and supplied together')
    if tax_filter not in {'all', 'taxable', 'tax-deferred', 'roth'}:
        raise HTTPException(422, 'unsupported investment tax filter')
    return investment_activity_feed(db, start_date, end_date, account_ids, tax_filter, trades_only, limit, offset)


class ExposureUpdate(BaseModel):
    stocks: Decimal = Field(ge=0, le=100, decimal_places=4)
    bonds: Decimal = Field(ge=0, le=100, decimal_places=4)
    cash: Decimal = Field(ge=0, le=100, decimal_places=4)
    other: Decimal = Field(ge=0, le=100, decimal_places=4)
    unknown: Decimal = Field(ge=0, le=100, decimal_places=4)
    source: str = Field(min_length=1, max_length=255)
    as_of: date

    @model_validator(mode='after')
    def validate_weights(self):
        if sum((self.stocks, self.bonds, self.cash, self.other, self.unknown)) != 100:
            raise ValueError('exposure percentages must add to 100')
        if not self.source.strip():
            raise ValueError('source is required')
        return self


@router.put('/investments/securities/{security_id}/exposure')
def update_investment_exposure(security_id: str, payload: ExposureUpdate, db: Session = Depends(get_db)):
    from app.models.models import InvestmentExposure, InvestmentSecurity
    if db.get(InvestmentSecurity, security_id) is None:
        raise HTTPException(status_code=404, detail='security not found')
    exposure = db.get(InvestmentExposure, security_id)
    if exposure is None:
        exposure = InvestmentExposure(security_id=security_id)
        db.add(exposure)
    for key, value in payload.model_dump().items():
        setattr(exposure, key, value.strip() if key == 'source' else value)
    db.commit()
    return {'status': 'saved'}


@router.post("/investments/sync/{item_id}")
def investments_sync(item_id: int, start_date: date, end_date: date, db: Session = Depends(get_db)):
    if not settings.investment_sync_enabled:
        raise HTTPException(status_code=409, detail="Investment data sync is not released yet")
    from app.services.investment_sync import InvestmentSyncService, validate_window
    try:
        validate_window(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    try:
        return InvestmentSyncService().sync_item(db, item_id, start_date, end_date)
    except Exception:
        raise HTTPException(status_code=502, detail="Investment sync failed; last-good data preserved") from None


@router.post("/investments/daily-sync")
def investments_daily_sync(db: Session = Depends(get_db)):
    """Collect one observation per active investment item; preserve failures per item."""
    if not settings.investment_sync_enabled:
        return {"status": "disabled", "results": []}
    from app.services.investment_sync import InvestmentSyncService
    from app.models.models import InvestmentValuation
    item_ids = [row[0] for row in (db.query(Item.id).join(Account, Account.item_id == Item.id)
                .filter(Item.status == "active", func.lower(Account.type).in_(["investment", "brokerage"]))
                .distinct().order_by(Item.id).all())]
    if not item_ids:
        return {"status": "no_items", "results": []}
    today = utcnow().date()
    start = today - timedelta(days=29)
    service = InvestmentSyncService()
    results = []
    for item_id in item_ids:
        try:
            attempted_at = utcnow()
            expected_ids = {row[0] for row in db.query(Account.id).filter(
                Account.item_id == item_id, func.lower(Account.type).in_(["investment", "brokerage"])
            ).all()}
            service.sync_item(db, item_id, start, today)
            observed_ids = {row[0] for row in db.query(InvestmentValuation.account_id).filter(
                InvestmentValuation.account_id.in_(expected_ids), InvestmentValuation.as_of_date == today,
                InvestmentValuation.observed_at >= attempted_at, InvestmentValuation.value.is_not(None)
            ).all()}
            results.append({"item_id": item_id, "status": "success" if expected_ids == observed_ids else "incomplete",
                            "expected_accounts": len(expected_ids), "valued_accounts": len(observed_ids)})
        except Exception:
            logger.error("Daily investment sync failed for item %d", item_id)
            results.append({"item_id": item_id, "status": "error"})
    return {"status": "error" if any(r["status"] != "success" for r in results) else "success",
            "results": results}


class InvestmentActivityReview(BaseModel):
    activity_id: int
    classification: Literal['deposit', 'withdrawal', 'internal']


class InvestmentTransferReview(BaseModel):
    outgoing_id: int
    incoming_id: int
    decision: Literal['same_transfer', 'separate']


@router.get('/investments/performance')
def investments_performance(start_date: date | None = None, end_date: date | None = None,
                            account_ids: list[int] | None = Query(None), tax_filter: str = 'all',
                            db: Session = Depends(get_db)):
    from app.services.investment_performance import investment_performance_report
    if (start_date is None) != (end_date is None) or (start_date and start_date > end_date):
        raise HTTPException(422, 'investment date bounds must be ordered and supplied together')
    if tax_filter not in {'all', 'taxable', 'tax-deferred', 'roth'}:
        raise HTTPException(422, 'unsupported investment tax filter')
    return investment_performance_report(db,start_date,end_date,account_ids,tax_filter)


def _active_investment_activity(db, activity_id):
    from app.models.models import InvestmentActivity
    from app.services.investment_sync import INVESTMENT_TYPES
    row = db.get(InvestmentActivity, activity_id)
    account = db.get(Account,row.account_id) if row else None
    item = db.get(Item,account.item_id) if account else None
    if not row or row.is_removed or not account or (account.type or '').lower() not in INVESTMENT_TYPES or not item or item.status != 'active':
        raise HTTPException(404, 'active investment activity not found')
    return row


@router.post('/investments/activity-decisions', dependencies=[Depends(current_review)])
def review_investment_activity(payload: InvestmentActivityReview, x_ledger_revision: int = Header(...), db: Session = Depends(get_db)):
    from app.models.models import InvestmentActivityDecision, InvestmentTransferDecision
    from app.services.investment_performance import _activity_override_allowed
    row = _active_investment_activity(db,payload.activity_id)
    if not _activity_override_allowed(row,payload.classification):
        raise HTTPException(422, 'classification is not supported by this provider record')
    if db.query(InvestmentTransferDecision).filter(InvestmentTransferDecision.status=='active',
            or_(InvestmentTransferDecision.outgoing_id==row.id,InvestmentTransferDecision.incoming_id==row.id)).first():
        raise HTTPException(409, 'undo the related transfer decision first')
    for previous in db.query(InvestmentActivityDecision).filter_by(activity_id=row.id,status='active').all():
        previous.status='reversed'; previous.reversed_at=utcnow()
    decision = InvestmentActivityDecision(activity_id=row.id, activity_revision=row.revision, classification=payload.classification)
    db.add(decision); db.commit()
    return {'id':decision.id,'status':'active'}


@router.delete('/investments/activity-decisions/{decision_id}', dependencies=[Depends(current_review)])
def undo_investment_activity(decision_id: int, x_ledger_revision: int = Header(...), db: Session = Depends(get_db)):
    from app.models.models import InvestmentActivityDecision, InvestmentTransferDecision
    decision=db.get(InvestmentActivityDecision,decision_id)
    if not decision or decision.status != 'active': raise HTTPException(404,'active activity decision not found')
    if db.query(InvestmentTransferDecision).filter(InvestmentTransferDecision.status=='active',
            or_(InvestmentTransferDecision.outgoing_id==decision.activity_id,InvestmentTransferDecision.incoming_id==decision.activity_id)).first():
        raise HTTPException(409,'undo the related transfer decision first')
    decision.status='reversed'; decision.reversed_at=utcnow(); db.commit()
    return {'status':'reversed'}


@router.post('/investments/transfer-decisions', dependencies=[Depends(current_review)])
def review_investment_transfer(payload: InvestmentTransferReview, x_ledger_revision: int = Header(...), db: Session = Depends(get_db)):
    from app.models.models import InvestmentTransferDecision
    from app.services.investment_performance import _reviewed_transfer_candidate
    outgoing=_active_investment_activity(db,payload.outgoing_id)
    incoming=_active_investment_activity(db,payload.incoming_id)
    if outgoing.account_id == incoming.account_id:
        raise HTTPException(422,'transfer records must be from different accounts')
    out_kind,out_review=_reviewed_transfer_candidate(db,outgoing)
    in_kind,in_review=_reviewed_transfer_candidate(db,incoming)
    if out_kind!='withdrawal' or in_kind!='deposit':
        raise HTTPException(422,'records must be eligible opposite-direction USD movements')
    active=db.query(InvestmentTransferDecision).filter_by(status='active').all()
    if any(d.outgoing_id==outgoing.id and d.incoming_id==incoming.id for d in active):
        raise HTTPException(409,'this pair already has a decision')
    if payload.decision=='same_transfer' and any(d.decision=='same_transfer' and
        (d.outgoing_id in (outgoing.id,incoming.id) or d.incoming_id in (outgoing.id,incoming.id)) for d in active):
        raise HTTPException(409,'one of these records is already paired')
    decision=InvestmentTransferDecision(outgoing_id=outgoing.id,incoming_id=incoming.id,
        outgoing_revision=outgoing.revision,incoming_revision=incoming.revision,
        outgoing_activity_decision_id=out_review,incoming_activity_decision_id=in_review,decision=payload.decision)
    db.add(decision); db.commit()
    return {'id':decision.id,'status':'active'}


@router.delete('/investments/transfer-decisions/{decision_id}', dependencies=[Depends(current_review)])
def undo_investment_transfer(decision_id: int, x_ledger_revision: int = Header(...), db: Session = Depends(get_db)):
    from app.models.models import InvestmentTransferDecision
    decision=db.get(InvestmentTransferDecision,decision_id)
    if not decision or decision.status != 'active': raise HTTPException(404,'active transfer decision not found')
    decision.status='reversed'; decision.reversed_at=utcnow(); db.commit()
    return {'status':'reversed'}


@router.post('/investments/history')
def investments_history(account_ids: list[int] | None = Query(None), tax_filter: str = 'all', db: Session = Depends(get_db)):
    """Request available older Plaid activity without treating omissions as deletions."""
    if not settings.investment_sync_enabled:
        raise HTTPException(409,'Investment data sync is not enabled')
    if tax_filter not in {'all','taxable','tax-deferred','roth'}:
        raise HTTPException(422,'unsupported investment tax filter')
    from app.services.investment_sync import InvestmentSyncService, selected_investment_accounts
    accounts=selected_investment_accounts(db,account_ids,tax_filter)
    item_ids=sorted({a.item_id for a in accounts if db.get(Item,a.item_id) and db.get(Item,a.item_id).status=='active'})
    end=utcnow().date(); start=end-timedelta(days=729)
    service=InvestmentSyncService(); results=[]
    for item_id in item_ids:
        try:
            service.sync_item(db,item_id,start,end,reconcile_missing=False)
            results.append({'item_id':item_id,'status':'success'})
        except Exception:
            db.rollback()
            results.append({'item_id':item_id,'status':'error'})
    return {'start_date':str(start),'end_date':str(end),'results':results,
            'status':'no_items' if not results else 'error' if any(r['status']=='error' for r in results) else 'success'}
