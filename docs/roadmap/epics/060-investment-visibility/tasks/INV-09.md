---
id: INV-09
epic: 060-investment-visibility
title: Independently verify the initial visibility milestone
status: in-progress
dependencies: ["INV-08"]
superseded_by: null
assigned_agent: independent-verifier
created: 2026-11-10
---

## Acceptance Criteria

- [ ] Verify actual responsive UI interactions and backend evidence for balances, holdings, filtered scope, observed history, freshness and missing data; record source commit and limitations.
- [ ] Confirm navigation has no lost review/net-worth workflow, count/drilldown parity remains intact, and investment-only data never appears on Spending.
- [ ] Issue an explicit M3 release verdict in artifacts/INV-09-verification.md; balances may ship independently of future contribution and return work.

## Technical Context / Test Plan

Read [the epic](../_epic.md) and [its spirit](../spirit.md). Preserve server-side investment/spending isolation throughout this task. Reuse existing project test directories and synthetic/redacted fixtures; put substantive reports in `artifacts/` prefixed `INV-09` and link them from this log when created. Implementation tasks consume frozen tests; verification tasks require a verifier other than the implementer and actual source-commit evidence.

## Execution Log

- 2026-11-10: Task specified for the staged investment-visibility epic. Not started; no implementation, provider validation, failing-test baseline or independent verification claimed.
- 2026-11-18: Independent verification started by independent-verifier on source `babdd3b` (`feat/investment-visibility`).
- 2026-11-18: Backend focused verification passed 47 tests across visibility, ingestion, ingestion regressions, isolation, review regressions, and spending accuracy invariants. Frontend production build emitted successfully; constrained Vitest and tsc exceeded the host memory limit. Source review found missing Investments UI filters/date/qualification disclosures and a tax-scope leak in the no-history fallback. See [INV-09 verification](../artifacts/INV-09-verification.md). Verdict: **NOT READY / FAIL**; task remains in-progress for implementation fixes and re-verification.
- 2026-11-18: Follow-up independently verified source `8d66313` after native tax/account/date filters and the tax-scoped fallback amendment. The focused backend suite passed 47 tests and spending isolation remained clean. Rendered browser evidence was unavailable; frontend build, Vitest, and tsc were SIGTERM'd by the host memory limit. Source review found the date inputs omitted from the React Query key, so date changes do not reliably refetch. See [INV-09 verification](../artifacts/INV-09-verification.md). Explicit M3 verdict: **NOT READY / FAIL**; task remains in-progress.
- 2026-11-18: Final independent re-verification at `289e2d2` confirmed date values now participate in the query key and the backend suite remains 47 passed. Browser tooling remains unavailable and frontend checks remain memory-bound; explicit M3 verdict remains **NOT READY / FAIL**, task in-progress.
- 2026-11-18: Final independent re-verification of source `289e2d2` confirmed `startDate` and `endDate` are now included in the Investments React Query key. The shared-venv focused backend suite passed 47 tests; production build emitted successfully before post-build host-memory termination, while `tsc` was killed at the 502/512 MiB bound. Browser tooling remains unavailable, so rendered responsive interaction evidence is still absent. See [INV-09 verification](../artifacts/INV-09-verification.md). Explicit M3 verdict remains **NOT READY / FAIL**; task remains in-progress.
- 2026-11-20: Consolidated duplicate GitHub workflows into the existing authoritative `Tests` workflow. The frontend job uses Node 24 and runs `npm ci`, typecheck, the full Vitest suite, and the production build on each push/PR; successful builds retain `frontend-dist` for seven days. This moves memory-intensive gates off Homepi without weakening INV-09: rendered responsive interaction evidence is still required before the M3 verdict can change.

- 2026-11-29: Preview is reachable and now includes readable security metadata and holding-level cost basis. Current follow-up remains subject to independent responsive UI verification; preserve NOT READY verdict rather than treating local API checks or user preview access as full acceptance.
- 2026-12-03: Resumed on `feat/investment-visibility` at `25dcf51` with local UI fixes. Account choices now survive account/date filtering, tax changes reset the selected account, both date bounds are required before filtering, out-of-window fallback observations are labeled, and non-USD values are no longer shown as USD. Chromium on Homepi exercised scope changes, date validation/recovery, and holdings at 360 px and 1280 px without document overflow. Focused backend suite: 47 passed. This was an implementation smoke check, not independent release signoff. The isolated preview runs on Homepi loopback port 5174 with live sync disabled; OpenClaw reported the portal network-unreachable from the requesting browser, and Tailscale Serve changes require elevated host access. Production was not changed.
- 2026-12-03: Restored a discoverable path to the existing review queue under More and adopted the shared investment date selector. Build, typecheck, 19 focused backend tests and mobile/desktop browser smoke passed; see [verification follow-up](../artifacts/INV-09-verification.md). Independent signoff remains open.
- 2026-12-28: Independent re-verification at `57b1735` passed 58 focused backend checks and built the frontend. Chromium and the real API reproduced the historical as-of date being shown alongside a later balance and holdings, and a 422 from the Likely refunds drilldown. Verdict **NOT READY / FAIL**; see [evidence and reproduction](../artifacts/INV-09-verification.md#2026-12-28-independent-re-verification).
- 2026-12-28: Implemented fixes for both independent findings at `6567dbf` and verified against synthetic data and the updated preview; see [implementation evidence](../artifacts/INV-09-verification.md#2026-12-28-implementation-follow-up). Independent re-verification pending.

- 2026-12-28: Follow-up review flagged a pending-transfer drilldown truncation risk. Fixed in `bde3313`; typecheck, production build, and 31 focused backend checks passed. Independent responsive re-verification is still required. See [verification follow-up](../artifacts/INV-09-verification.md#2026-12-28-pending-transfer-follow-up).
