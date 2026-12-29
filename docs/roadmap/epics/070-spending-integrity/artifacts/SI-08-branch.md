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

## 2026-12-29 follow-up at 4a3fdf1

This update supersedes the repeated-payment, cross-panel revision and balance-check gaps in the earlier branch record. Independent release acceptance is still pending.

- 5662c67 checks manual eligibility within the posting window before requiring one valid counterpart on both sides. October and November payments of the same amount now each get their own suggestion. Ties and rejected pairs stay unpaired. Suggestions have no effect on totals.
- c7a5f5d adds a per-account reference on the first eligible incremental sync with completed Plaid history. A second successful sync enables comparison, including on the same day. Separate checkpoints survive overwrites of daily chart snapshots. Balance changes are compared to the change in cumulative signed posted movements since the reference. Include transfers and exclude pending and suppressed duplicates. Reverse the Plaid sign for deposit accounts. A no-change sync preserves an outstanding difference. Backfill, incomplete history, missing current balances and incompatible currency invalidate the reference. Failed or stale syncs suspend comparison.
- The Balance changes card reports consistent, review or unverified. It uses existing USD deposit and credit data only. [Plaid balance guidance](https://plaid.com/docs/api/products/transactions/) allows cached values. This is a comparison of sync observations. Cutoffs can differ, two missing entries can offset, and a correction to earlier history can affect the difference. Agreement cannot certify complete bank history. No automatic balancing entry is created.
- 4a3fdf1 pins protected ledger GETs to an explicit SQLite read transaction and returns X-Ledger-Revision. The shared client checks the revision after decoding, rejects older responses and resets panel queries on an advance. A visible tab checks once per minute and on focus or reconnect. The PWA shell stays available offline. Financial endpoints require network access. Restart the updated backend with startup schema patches before loading the new client.

### Local results

- Backend suite with coverage passed 367 tests with two warnings, 87.88% combined coverage.
- Frontend typecheck, 103 tests in America/Los_Angeles and production build passed. Tests include stale body decoding, same-revision reuse and cancellation of in-flight sibling queries.
- Check the original household incident, actual institution refresh timing, responsive interaction and PWA upgrade behavior before release. All implementation checks here used synthetic records.
