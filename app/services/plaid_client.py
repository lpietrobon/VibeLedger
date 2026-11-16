from collections import Counter
from datetime import date
import hashlib
import json
from typing import Any

from app.core.config import settings


class PlaidClient:
    def __init__(self) -> None:
        self._client = None
        self._mock = settings.plaid_use_mock

        if self._mock:
            return

        if not settings.plaid_client_id or not settings.plaid_secret:
            raise ValueError("PLAID_CLIENT_ID and PLAID_SECRET are required when PLAID_USE_MOCK=false")

        try:
            import plaid
            from plaid.api import plaid_api

            host_map = {
                "sandbox": plaid.Environment.Sandbox,
                "production": plaid.Environment.Production,
            }
            env = settings.plaid_env.lower()
            if env == "development":
                # plaid-python v16 exposes Sandbox/Production only; map development to sandbox-compatible host.
                env = "sandbox"
            host = host_map.get(env)
            if not host:
                raise ValueError("PLAID_ENV must be sandbox|development|production")

            configuration = plaid.Configuration(
                host=host,
                api_key={
                    "clientId": settings.plaid_client_id,
                    "secret": settings.plaid_secret,
                },
            )
            api_client = plaid.ApiClient(configuration)
            self._client = plaid_api.PlaidApi(api_client)
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Plaid SDK client: {e}") from e

    @staticmethod
    def _investment_payload(response):
        return response.to_dict() if hasattr(response, "to_dict") else response

    def get_investment_holdings(self, access_token: str) -> dict:
        if self._mock:
            return {"accounts": [], "securities": [], "holdings": []}
        from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest
        return self._investment_payload(self._client.investments_holdings_get(
            InvestmentsHoldingsGetRequest(access_token=access_token)))

    def get_investment_transactions(self, access_token: str, start_date: date, end_date: date) -> dict:
        from app.services.investment_sync import validate_window
        validate_window(start_date, end_date)
        if self._mock:
            return {"investment_transactions": [], "securities": []}
        from plaid.model.investments_transactions_get_request import InvestmentsTransactionsGetRequest
        from plaid.model.investments_transactions_get_request_options import InvestmentsTransactionsGetRequestOptions
        rows, securities, seen = [], {}, set()
        expected = None
        while True:
            request = InvestmentsTransactionsGetRequest(access_token=access_token,
                start_date=start_date, end_date=end_date,
                options=InvestmentsTransactionsGetRequestOptions(count=500, offset=len(rows)))
            page = self._investment_payload(self._client.investments_transactions_get(request))
            total = page.get("total_investment_transactions")
            batch = page.get("investment_transactions")
            if not isinstance(total, int) or total < 0 or not isinstance(batch, list):
                raise ValueError("incomplete investment page")
            if expected is None: expected = total
            if total != expected or len(rows)+len(batch) > total:
                raise ValueError("unstable investment pagination")
            for row in batch:
                key = row.get("investment_transaction_id")
                if not key or key in seen: raise ValueError("duplicate investment page identity")
                seen.add(key)
            rows.extend(batch)
            if not isinstance(page.get("securities"), list):
                raise ValueError("incomplete investment securities page")
            for security in page["securities"]:
                key = security.get("security_id")
                if not key or (key in securities and securities[key] != security):
                    raise ValueError("unstable investment security metadata")
                securities[key] = security
            if len(rows) == total: break
            if not batch: raise ValueError("incomplete investment pagination")
        return {"investment_transactions": rows, "securities": list(securities.values())}

    def create_investment_link_token(self, user_id: str) -> dict:
        """Prepare NEW investment connections only; not wired to public routes.

        Calling this against production requires entitlement/billing clearance.
        Existing Items must use a separately verified update-mode flow instead.
        No token exchange, account ingestion, or bank sync occurs here.
        """
        if self._mock:
            return {"link_token": f"mock-investment-link-{user_id}"}
        return self._create_link_token(user_id, ["investments"])

    def create_investment_update_token(self, user_id: str, access_token: str) -> dict:
        """Collect additional consent on an existing Item, without initializing data."""
        if self._mock:
            return {"link_token": f"mock-investment-update-{user_id}"}
        from plaid.model.country_code import CountryCode
        from plaid.model.link_token_create_request import LinkTokenCreateRequest
        from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
        from plaid.model.link_token_create_request_update import LinkTokenCreateRequestUpdate
        from plaid.model.products import Products

        kwargs = dict(
            user=LinkTokenCreateRequestUser(client_user_id=user_id),
            client_name="VibeLedger", language="en",
            country_codes=[CountryCode(c.strip()) for c in settings.plaid_country_codes.split(",") if c.strip()],
            access_token=access_token,
            additional_consented_products=[Products("investments")],
            update=LinkTokenCreateRequestUpdate(account_selection_enabled=True),
        )
        if settings.plaid_redirect_uri:
            kwargs["redirect_uri"] = settings.plaid_redirect_uri
        response = self._client.link_token_create(LinkTokenCreateRequest(**kwargs))
        return {"link_token": response["link_token"]}

    def create_link_token(self, user_id: str) -> dict:
        return self._create_link_token(
            user_id, [p.strip() for p in settings.plaid_products.split(",") if p.strip()]
        )

    def _create_link_token(self, user_id: str, product_names: list[str]) -> dict:
        if self._mock:
            return {"link_token": f"mock-link-token-{user_id}"}

        from plaid.model.country_code import CountryCode
        from plaid.model.link_token_create_request import LinkTokenCreateRequest
        from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
        from plaid.model.link_token_transactions import LinkTokenTransactions
        from plaid.model.products import Products

        products = [Products(p) for p in product_names]
        country_codes = [CountryCode(c.strip()) for c in settings.plaid_country_codes.split(",") if c.strip()]

        req_kwargs: dict[str, Any] = {
            "user": LinkTokenCreateRequestUser(client_user_id=user_id),
            "client_name": "VibeLedger",
            "products": products,
            "country_codes": country_codes,
            "language": "en",
        }
        if settings.plaid_redirect_uri:
            req_kwargs["redirect_uri"] = settings.plaid_redirect_uri
        if Products("transactions") in products:
            # Request the maximum history Plaid allows (730 days / 2 years).
            # Only takes effect for newly-created items; cannot be changed
            # retroactively for an item that's already linked.
            req_kwargs["transactions"] = LinkTokenTransactions(days_requested=730)

        request = LinkTokenCreateRequest(**req_kwargs)
        response = self._client.link_token_create(request)
        return {"link_token": response["link_token"]}

    def exchange_public_token(self, public_token: str) -> dict:
        if self._mock:
            return {
                "access_token": f"access-{public_token}",
                "item_id": "item-mock-123",
            }

        from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

        request = ItemPublicTokenExchangeRequest(public_token=public_token)
        response = self._client.item_public_token_exchange(request)
        return {
            "access_token": response["access_token"],
            "item_id": response["item_id"],
        }

    def get_accounts(self, access_token: str) -> list[dict[str, Any]]:
        if self._mock:
            mock_id = self._mock_identity(access_token)
            return [
                {
                    "account_id": f"acct-mock-{mock_id}",
                    "name": "Mock Checking",
                    "official_name": "Mock Checking Account",
                    "mask": "0000",
                    "type": "depository",
                    "subtype": "checking",
                    "current_balance": 1000.00,
                    "available_balance": 1000.00,
                    "iso_currency_code": "USD",
                    "limit": None,
                }
            ]

        from plaid.model.accounts_get_request import AccountsGetRequest

        request = AccountsGetRequest(access_token=access_token)
        response = self._client.accounts_get(request)
        out: list[dict[str, Any]] = []
        for a in response.get("accounts", []):
            b = a.get("balances", {})
            out.append(
                {
                    "account_id": a.get("account_id"),
                    "name": a.get("name"),
                    "official_name": a.get("official_name"),
                    "mask": a.get("mask"),
                    "type": str(a.get("type")) if a.get("type") is not None else None,
                    "subtype": str(a.get("subtype")) if a.get("subtype") is not None else None,
                    "current_balance": b.get("current"),
                    "available_balance": b.get("available"),
                    "iso_currency_code": b.get("iso_currency_code"),
                    "limit": b.get("limit"),
                }
            )
        return out

    def get_investment_readiness(self, access_token: str) -> dict[str, Any]:
        """Read existing Item metadata without initializing Investments.

        This is a coverage-spike diagnostic, not an entitlement check or a
        successful holdings/activity sync. Product availability, billing and
        consent are separate signals; absent metadata means unknown. The
        allowlisted summary deliberately omits account identity and balances.
        No Link, refresh, investment endpoint, or database write is performed.
        Provider failures propagate rather than producing partial success.
        """
        item: Any = {}
        if not self._mock:
            from plaid.model.item_get_request import ItemGetRequest

            response = self._client.item_get(ItemGetRequest(access_token=access_token))
            item = response["item"]

        accounts = self.get_accounts(access_token)
        counts = Counter(
            (account.get("type") or "unknown", account.get("subtype") or "unknown")
            for account in accounts
        )
        product_flags = {}
        for field in ("available_products", "billed_products", "consented_products"):
            products = item.get(field)
            product_flags[field] = (
                None if products is None else any(str(product) == "investments" for product in products)
            )
        return {
            "source": "mock" if self._mock else "provider_metadata",
            "coverage_verified": False,
            "investment_products": product_flags,
            "account_types": [
                {"type": account_type, "subtype": subtype, "count": count}
                for (account_type, subtype), count in sorted(counts.items())
            ],
        }

    def sync_transactions(self, access_token: str, cursor: str | None = None) -> dict:
        if self._mock:
            mock_id = self._mock_identity(access_token)
            return {
                "added": [
                    {
                        "transaction_id": f"txn-mock-{mock_id}",
                        "account_id": f"acct-mock-{mock_id}",
                        "date": str(date.today()),
                        "amount": 12.34,
                        "name": "Coffee Shop",
                        "merchant_name": "Coffee Shop",
                        "plaid_category_primary": "FOOD_AND_DRINK",
                        "pending": False,
                    }
                ],
                "modified": [],
                "removed": [],
                "next_cursor": "cursor-1" if cursor is None else f"{cursor}-next",
                "has_more": False,
            }

        from plaid.model.transactions_sync_request import TransactionsSyncRequest

        all_added: list[dict[str, Any]] = []
        all_modified: list[dict[str, Any]] = []
        all_removed: list[dict[str, Any]] = []
        next_cursor = cursor
        restarts = 0

        while True:
            if next_cursor is None:
                request = TransactionsSyncRequest(access_token=access_token)
            else:
                request = TransactionsSyncRequest(access_token=access_token, cursor=next_cursor)
            try:
                response = self._client.transactions_sync(request)
            except Exception as exc:
                try:
                    code = json.loads(getattr(exc, "body", "")).get("error_code")
                except (TypeError, ValueError, AttributeError):
                    code = None
                if code != "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION" or restarts >= 2:
                    raise
                restarts += 1
                next_cursor = cursor
                all_added.clear()
                all_modified.clear()
                all_removed.clear()
                continue

            all_added.extend([self._normalize_txn(t) for t in response.get("added", [])])
            all_modified.extend([self._normalize_txn(t) for t in response.get("modified", [])])
            all_removed.extend([{"transaction_id": t["transaction_id"]} for t in response.get("removed", [])])

            next_cursor = response.get("next_cursor")
            if not response.get("has_more"):
                break

        return {
            "added": all_added,
            "modified": all_modified,
            "removed": all_removed,
            "history_complete": str(response.get("transactions_update_status", "")) == "HISTORICAL_UPDATE_COMPLETE",
            "next_cursor": next_cursor,
            "has_more": False,
        }


    def get_historical_transactions(self, access_token: str, start_date: date, end_date: date) -> list[dict[str, Any]]:
        if self._mock:
            mock_id = self._mock_identity(access_token)
            # Mock implementation for historical transactions
            return [
                {
                    "transaction_id": f"txn-mock-hist-{mock_id}",
                    "account_id": f"acct-mock-{mock_id}",
                    "date": "2026-01-01",
                    "amount": 50.00,
                    "name": "Old Coffee Shop",
                    "merchant_name": "Old Coffee Shop",
                    "plaid_category_primary": "FOOD_AND_DRINK",
                    "pending": False,
                }
            ]

        from plaid.model.transactions_get_request import TransactionsGetRequest
        from plaid.model.transactions_get_request_options import TransactionsGetRequestOptions


        all_transactions: list[dict[str, Any]] = []
        offset = 0
        count = 500  # Max count per request

        while True:
            request_options = TransactionsGetRequestOptions(offset=offset, count=count)
            request = TransactionsGetRequest(
                access_token=access_token,
                start_date=start_date,
                end_date=end_date,
                options=request_options,
            )
            response = self._client.transactions_get(request)

            all_transactions.extend([self._normalize_txn(t) for t in response.get("transactions", [])])

            if len(response.get("transactions", [])) < count:
                break
            offset += count

        return all_transactions

    def remove_item(self, access_token: str) -> None:
        if self._mock:
            return

        from plaid.model.item_remove_request import ItemRemoveRequest

        request = ItemRemoveRequest(access_token=access_token)
        self._client.item_remove(request)

    @staticmethod
    def _mock_identity(access_token: str) -> str:
        """Keep mock records isolated per linked token, as Plaid records are."""
        return hashlib.sha256(access_token.encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def _normalize_txn(t: dict[str, Any]) -> dict[str, Any]:
        d = t.get("date")
        pfc = t.get("personal_finance_category") or {}
        normalized: dict[str, Any] = {
            "transaction_id": t["transaction_id"],
            "account_id": t["account_id"],
            "date": d.isoformat() if hasattr(d, "isoformat") else d,
            "amount": t["amount"],
            "name": t.get("name") or "",
            "merchant_name": t.get("merchant_name"),
            "plaid_category_primary": pfc.get("primary"),
            "pending": t.get("pending", False),
        }
        try:
            if hasattr(t, "to_dict"):
                normalized["_source"] = t.to_dict()
            else:
                normalized["_source"] = dict(t)
        except Exception:
            pass
        return normalized
