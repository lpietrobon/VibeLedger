# Spending integrity branch evidence

2026-12-28 · [Implementation revision 2c3cb44](https://github.com/lpietrobon/VibeLedger/commit/2c3cb44cad2a6626e0ab926e0f76cee0e53b3358) · Release acceptance open

The branch starts at main c06270f with epic commit 245cdda. The separate investment PR #27 was still open at review. Reconcile any overlapping schema, account and sync changes before merge. The task registry records formal acceptance dependencies. Several dependent tasks have implementation drafts on this branch while the policy changes and independent release verification remain open.

## Policy changes to review

| Example or test | Earlier behavior | Branch behavior |
| --- | --- | --- |
| SI delayed repayment | $60 expenses and $30 income | $30 expenses and $0 income. Show $30 outgoing and $30 incoming separately until paired. |
| SI candidate and refund | A suggestion suppressed a refund | A suggestion cannot change refund eligibility. |
| SI late competitor | Arrival order could keep a prior winner | Rebuild automatic matches on import and abstain on ties. |
| SI duplicate correction | View could suppress the original | Keep the original posting. A valid original may participate in a transfer. |
| SI fractional replay | Replay could remove a manual pair | Compare exact cent amounts before invalidation. |
| PI-19/20 weak signals | Ordinary contribution | Unchanged. A weak hint may open an issue. |
| PI-27/28 generic routes | Generic provider labels alone could neutralize both entries | Plain labels retain both entries. Positive fixtures now supply matching provider references. |
| PI-27/30 reused routes | Prior confirmations could silently train the matcher | Positive fixtures now require explicit permission. No opt-in is assumed for existing pairs. |

The prior expectations remain available at c06270f. The revised PI fixtures need explicit policy sign-off. References can be reused by institutions, so a match is evidence with residual risk. Assess false exclusions on local history before release. Scope is synthetic USD checks only. The observed household incident was never inspected directly.

## Verification record

- At baseline, the original nine synthetic examples produced six failures and three passes. All nine are in tests/test_spending_integrity.py alongside additional scenarios.
- The independent critic reproduced a corrected grocery charge remaining neutral, a wrong-direction refund changing totals, and a valid duplicate original failing the transfer check. Regression tests cover all three plus a withdrawn refund code. Fixes landed in d06e2cf.
- Backend run with python -m pytest -q --disable-warnings --cov --cov-report=term --tb=short passed 361 tests with two warnings. Combined coverage was 87.28% against 81.34% required.
- Frontend run in America/Los_Angeles passed npm run typecheck, npm test (100 tests) and npm run build. The dashboard component test covers 501 issues, passing checks, unverified checks, filters and paging.
- A synthetic in-memory SQLite run with 5,000 $10 debit rows and 510 strong payment signals returned $44,900 spending and zero income. The two API pages contained 510 distinct flagged IDs. One local check scan took about 0.13 seconds. An in-memory SQLite backup restored all 5,000 rows and $44,900 after a simulated deletion. This measures the scan only, excluding detection, network and browser rendering.
- The migration test applies startup patches repeatedly and checks stale action rejection. Import tests cover failure rollback, pagination restart, remote failure and local cleanup retry. No Plaid account or live credentials were used.

## Remaining release gates

1. Independently sign off the changed policy fixtures and verify the complete final revision, including ambiguous movements, reversals, partial payments, conflicting corrections and scope combinations. Check both undercount and overcount. The final implementation has not received independent release sign-off.
2. Run the before/after comparison on separate consistent private copies with networking disabled. Rehearse upgrading an actual older database, backup restoration and recovery of decisions made after the backup. Preserve current history. Never auto-reconnect a previously removed item.
3. Verify desktop, mobile, keyboard, offline recovery and cached client upgrades. The dashboard protects its writes by revision. Other pages do not yet enforce a single revision across all panels. Dashboard paging is local. The API returns the whole report. Large histories and repeated identical payment amounts need additional review.
4. Check reuse approval and revocation UX before exposing route training. The API accepts explicit permission. The dashboard defaults to a single decision. Full historical restatement tracking, persistent issue histories and aligned balance reconciliation remain open. Snapshot freshness uses a 48-hour local threshold. Unverified history and bank cutoffs cannot earn a green status.
5. Keep optional SI-09 deferred. There is no new Plaid entitlement, external data request or manual balance input. No production deployment or release decision is implied.
