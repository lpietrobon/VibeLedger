# INV-09 independent verification — M3 investment visibility

**Verifier:** independent-verifier  
**Date:** 2026-11-18  
**Source:** feat/investment-visibility at babdd3b (Implement investment balances and holdings visibility)  
**Fixture policy:** synthetic test fixtures only; no personal holdings or credentials used.

## Commands and results

- Backend focused command: python -m pytest -q tests/test_investment_visibility_tdd.py tests/test_investment_ingestion.py tests/test_investment_ingestion_regressions.py tests/test_investment_isolation.py tests/test_investment_review_regressions.py tests/test_spending_accuracy_invariants.py
  - **47 passed**, 1 existing Starlette/httpx deprecation warning.
  - Covers summary totals, holdings/history, empty-vs-zero, exact bounds, ingestion, ingestion regressions, account isolation, review regressions, and spending accuracy/isolation invariants.
- npm run build in frontend
  - Vite transformed 2,496 modules and emitted the Investments chunk successfully; the wrapper was subsequently killed by the host memory limit after the successful build output.
- npm exec -- vitest run --pool=forks --no-file-parallelism --maxWorkers=1 src/routes/time04-cross-screen.test.tsx
  - Could not complete: host memory limit exceeded (579 MiB observed; 575 MiB limit).
- npm exec -- tsc --noEmit --pretty false
  - Could not complete: host memory limit exceeded (606 MiB observed; 574 MiB limit).
- Browser interaction evidence was unavailable: no browser-control tool was exposed in this verifier session. The production bundle and source inspection are the strongest rendered/source evidence available.

## Evidence reviewed

- frontend/src/routes/investments.tsx renders available/not-connected/empty/error states, total value, null gain, account rows, holdings table, observed history table, as-of/provenance, and accessible table captions.
- frontend/src/App.tsx maps both /investments and compatibility /overview to Investments; / remains Spending.
- frontend/src/components/layout/AppShell.tsx includes Investments navigation while retaining Spending, Recurring, Transactions, Accounts, and More.
- app/services/investment_sync.py computes server-side totals, scoped holdings/history, freshness, coverage, observed provenance, and null gain.
- app/api/routes.py accepts exact ordered bounds, repeated account_ids, and all|taxable|tax-deferred|roth filters.

## Findings

### Release-blocking

1. **UI does not implement the frozen filter/date contract.** InvestmentsPage calls getInvestmentSummary() with no account IDs, tax filter, or date bounds and renders no account/tax selector or shared date selector. The API supports these parameters, but a user cannot exercise them from the route.
2. **UI omits required qualification disclosures.** The page shows as-of/provenance and per-account freshness/coverage, but does not show effective_range, history_coverage, duplicate_account_coverage, currency qualification, or exact first/last observed bounds. This prevents the required visible completeness/coverage interpretation.
3. **Backend fallback can violate selected scope.** In app/services/investment_sync.py, when a requested range produces no history, the fallback loops over query.all() without reapplying tax_matches; a scoped tax-filter request can therefore append latest history from accounts outside the selected tax scope. Add a regression test and apply the same scope to the fallback before release.

### Passed

- Null gain is preserved as unavailable, not zero.
- Missing/not-connected and empty valuation states are distinguished.
- Holdings, observed history, as-of and provenance are server-backed.
- Investments and spending routes remain separate; focused spending-isolation/accuracy tests pass.
- /overview compatibility remains, and existing Accounts/Transactions/review navigation is retained in source.

## Verdict

**M3 verdict: NOT READY / FAIL.** Backend contracts and spending isolation pass, but the route does not yet expose the frozen scoped/date/coverage contract and the backend no-history fallback has a tax-scope leak. Keep INV-09 **in-progress** and INV-08 unchanged; implementation owner should address the findings, add regression coverage, and request re-verification.

## Final re-verification at date-key fix (independent-verifier, 2026-11-18)

Source `289e2d2` was independently checked. The shared-venv focused backend suite passed 47 tests, including spending isolation; the tax-scoped fallback is fixed and the date controls now participate in the React Query key. Frontend build emitted before host memory termination; tsc/Vitest were terminated by the memory limit. Browser tooling is unavailable in this environment, so no responsive rendered interaction evidence can be claimed.

**Explicit M3 verdict: NOT READY / FAIL.** The remaining blocker is unavailable browser evidence; INV-09 stays in-progress.

## 2026-11-18 re-verification after filter amendment

**Verifier:** independent-verifier (follow-up)

**Implementation source:** `8d66313` (`Add investment scope and date filters`), parent `babdd3b`; current checkout also contains documentation commit `68d3193`.
**Fixture policy:** synthetic test fixtures only; no personal holdings or credentials used.

### Commands and results

- `python -m pytest -q tests/test_investment_visibility_tdd.py tests/test_investment_ingestion.py tests/test_investment_ingestion_regressions.py tests/test_investment_isolation.py tests/test_investment_review_regressions.py tests/test_spending_accuracy_invariants.py`
  - The system Python has no pytest (`/usr/bin/python: No module named pytest`).
- `/home/skywalker/VibeLedger/.venv/bin/python -m pytest -q tests/test_investment_visibility_tdd.py tests/test_investment_ingestion.py tests/test_investment_ingestion_regressions.py tests/test_investment_isolation.py tests/test_investment_review_regressions.py tests/test_spending_accuracy_invariants.py`
  - **47 passed**, 1 existing Starlette/httpx deprecation warning, 12.33s.
- `npm run build` (frontend)
  - Vite transformed 2,496 modules, then the host terminated the process with `SIGTERM` during chunk rendering under the memory limit; no completed build claim.
- `npm exec -- vitest run --pool=forks --no-file-parallelism --maxWorkers=1 src/routes/time04-cross-screen.test.tsx`
  - Host terminated with `SIGTERM` under the memory limit before completion.
- `npm exec -- tsc --noEmit --pretty false`
  - Host terminated with `SIGTERM` under the memory limit before completion.
- Browser/rendered responsive verification
  - **Unavailable:** no browser-control tool is exposed in this verifier session. No rendered interaction or screenshot evidence is claimed.
- `/home/skywalker/VibeLedger/.venv/bin/python docs/roadmap/scan.py`
  - Run after documentation edits; generated roadmap outputs were checked into the verification commit.

### Re-verification evidence

- `app/services/investment_sync.py` now reapplies `tax_matches(a)` in the no-history fallback, and the focused backend suite passes the amended filter/date/isolation contracts.
- `frontend/src/routes/investments.tsx` now renders keyboard-reachable tax-scope, account, From, and To controls and sends the values to `getInvestmentSummary`.
- **Release-blocking finding remains:** the React Query key is `['investments-summary', taxFilter, accountId]` and omits `startDate` and `endDate`. The date controls update local state, but changing either date does not invalidate/refetch the query; the visible date filter therefore does not work reliably. This is an implementation finding, not changed by this verification.
- Source inspection confirms Investments remains separate from Spending and the route retains existing review/net-worth navigation paths. The date-query-key defect prevents passing the complete M3 UI contract.

### Explicit M3 verdict

**M3 verdict: NOT READY / FAIL.** Backend focused verification and spending isolation pass, and the amended tax-scope fallback is fixed. INV-09 remains **in-progress**; do not mark it done until the date values are included in the query key and a verifier can complete rendered responsive interaction evidence (or an approved equivalent environment is supplied).

## 2026-11-18 final re-verification at date-key fix

**Verifier:** independent-verifier (final follow-up)

**Implementation source:** `289e2d2` (`Refetch investment summary when date scope changes`), on `feat/investment-visibility`; the checkout also contains this artifact/task update. Fixture policy remains synthetic test fixtures only; no personal holdings or credentials used.

### Commands and results

- `/home/skywalker/VibeLedger/.venv/bin/python -m pytest -q tests/test_investment_visibility_tdd.py tests/test_investment_ingestion.py tests/test_investment_ingestion_regressions.py tests/test_investment_isolation.py tests/test_investment_review_regressions.py tests/test_spending_accuracy_invariants.py`
  - **47 passed**, 1 existing Starlette/httpx deprecation warning, 11.95s.
- `npm run build` (frontend)
  - Vite transformed 2,496 modules and emitted the production bundle successfully in 2.77s; the wrapper was then killed by the host memory limit at 520/517 MiB.
- `npm exec -- tsc --noEmit --pretty false`
  - Host killed the process at 502/512 MiB.
- Browser/rendered responsive verification
  - **Unavailable:** no browser-control tool is exposed in this verifier session. No rendered interaction or screenshot evidence is claimed.

### Re-verification evidence

- `frontend/src/routes/investments.tsx` now uses `queryKey: ["investments-summary", taxFilter, accountId, startDate, endDate]`; both date controls therefore participate in query invalidation/refetch.
- The backend focused suite continues to pass, including investment visibility, ingestion, account isolation, review regressions, and spending-accuracy/isolation invariants.
- The production bundle contains the Investments chunk, but rendered responsive behavior could not be exercised. Type-checking remains constrained by the host memory limit.

### Explicit M3 verdict

**M3 verdict: NOT READY / FAIL.** The prior date-query-key release blocker is fixed and backend evidence remains green, but rendered responsive interaction evidence cannot be obtained in this environment. INV-09 remains **in-progress**; do not mark it done without browser evidence or an approved equivalent environment.

## 2026-12-03 implementation follow-up (not independent signoff)

Source: `feat/investment-visibility` at `25dcf51` plus the local visibility follow-up. The prior route map had no explicit way to reach the existing Overview review queue after repointing `/overview`. More → Needs attention now opens that same queue at `/review#needs-attention`, retaining the original counts and server-side drilldowns. Accounts remains in primary navigation. Investments now uses the shared date selector with 1Y, Year, Custom, and Since tracked; a 3Y preset is not offered without evidence of coverage.

Homepi Chromium at 360 px and 1280 px rendered holdings without page overflow, sent bounded and unbounded summary requests through the date presets, and reached Needs attention through More with Accounts still visible. The production build and typecheck passed. The focused backend suite for count/drilldown parity, investment visibility and spending isolation passed all 19 tests. No live provider calls or production changes. The preview is served on Homepi loopback port 5174 for the owner's existing SSH forward.

These checks were performed by the implementer. Independent INV-09 signoff remains open, so INV-10 and INV-13 remain blocked.

## 2026-12-28 preview data checkpoint

The Homepi SSH preview on port 5174 uses an isolated SQLite snapshot whose latest holdings and valuation observations are both dated 2026-11-28. Its backend runs with mock Plaid and investment sync disabled. The global Refresh action posts to the transaction sync endpoint, not the dedicated Investments collector. A successful Refresh therefore does not advance the Investments as-of date. This is a preview limitation, not independent verification of live provider freshness. No live refresh or production change was made.

## 2026-12-28 independent re-verification

The independent verifier tested a clean archive of local source commit `57b1735` using synthetic data on an isolated FastAPI/SQLite instance and Chromium. The production frontend build succeeded and 58 focused backend checks passed.

**Release blocker:** In the real REST response and the 360 px and 1280 px Investments page, a custom January 10–20 range showed a $1,600 latest (December) total and a $1,500 December holding alongside “As of 20 Jan” and a final January history value of $1,300. The page does not qualify the current figures separately from the historical range, so the visible as-of date misrepresents the balance. Fix the valuation/date contract and add a fixture with different in-range and latest values before re-verification.

**Second release blocker:** More → Needs attention renders the Likely refunds count, but clicking it requests `/transactions` with `limit=2000`; the real API returns HTTP 422. The backend parity test uses `limit=500` and does not cover the browser request. Use supported pagination without truncating the matching transaction set, and check parity through the browser.

**M3 verdict: NOT READY / FAIL.** INV-09 remains in progress; INV-10 and INV-13 remain blocked. No production release or live-provider freshness validation was attempted.

## 2026-12-28 implementation follow-up

Local source `6567dbf`: the summary chooses the latest observation per account inside the exact requested bounds and does not fall back to out-of-range data. Holdings are only shown when retained from that same observation; date windows without observations show unavailable rather than zero. Transaction drilldowns keep server-side filters and request up to 500 records at a time, with a Load more action.

Chromium with the independent verifier's synthetic fixtures reproduced the original January selection at 360 and 1280 px: both now show the January $1,300 balance and no December holdings. All three formerly failing transaction drilldowns returned HTTP 200 with matching fixture counts (1 refund, 1 uncategorized, 4 unreviewed); transfer review also returned 200. The production build, typecheck, 77 backend checks and 66 focused frontend checks passed. Port 5174 was updated; its November 28 data and disabled live sync are unchanged. This is implementer verification, not a replacement M3 verdict.

## 2026-12-28 pending-transfer follow-up

The follow-up reviewer flagged that the review summary counted all pending pairs, but the Transfers page fetched only the newest 1,000 mixed-status pairs and computed its count from that page. A pending pair older than 1,000 confirmed pairs could be absent from the drilldown.

Implementation `bde3313` changes the review link to open the pending-only list using the existing API filter. The pending and all-pairs views now use API totals and expose additional pages. Typecheck, the production build and 31 focused tests across transfer API, investment visibility, isolation and review regressions passed. No completed independent browser result was received for this revision. **M3 remains not release-approved; INV-09 remains in progress.**
