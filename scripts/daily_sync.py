#!/usr/bin/env python3
"""Run VibeLedger's all-active-items sync through its authenticated local API."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv


REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = Path(os.environ.get("VIBELEDGER_ENV_FILE", REPO_ROOT / ".env"))


def main() -> int:
    load_dotenv(ENV_FILE)
    token = os.environ.get("VIBELEDGER_API_TOKEN")
    if not token:
        print(f"VIBELEDGER_API_TOKEN is missing (env file: {ENV_FILE})", file=sys.stderr)
        return 2

    base_url = os.environ.get("VIBELEDGER_LOCAL_API_URL", "http://127.0.0.1:8000")
    result = None
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/sync/all",
            headers={"Authorization": f"Bearer {token}"},
            timeout=300.0,
        )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        print(f"VibeLedger sync request failed: {exc}", file=sys.stderr)

    if result is not None:
        print(json.dumps({"transactions": {"summary": result.get("summary"), "statuses": [i.get("status") for i in result.get("results", [])]}}, sort_keys=True))
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/investments/daily-sync",
            headers={"Authorization": f"Bearer {token}"}, timeout=300.0,
        )
        response.raise_for_status()
        investment = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        print(f"Investment sync request failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"investments": investment}, sort_keys=True))
    failures = [
        item
        for item in (result or {}).get("results", [])
        if item.get("status") not in {"success", "skipped"}
    ]
    return 1 if result is None or failures or investment.get("status") != "success" else 0


if __name__ == "__main__":
    raise SystemExit(main())
