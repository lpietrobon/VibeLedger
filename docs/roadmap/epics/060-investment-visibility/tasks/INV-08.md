---
id: INV-08
epic: 060-investment-visibility
title: Build the Investments balances and holdings experience
status: done
dependencies: ["INV-07", "TIME-03"]
superseded_by: null
assigned_agent: gpt-5.6-luna
created: 2026-11-10
---

## Acceptance Criteria

- [x] Implement the accepted balances/holdings/history UI and server-computed investment summaries, with All investments default and explicit account/tax filters.
- [x] Reuse the shared date selector/engine; preserve date-epic applicability documentation and do not create conflicting ad hoc window semantics.
- [x] Implement only the navigation outcome documented in INV-06: replacement is conditional on preserving unique Overview functionality and old-route compatibility. Keep absent performance metrics unavailable rather than zero.
- [x] Pass frozen UI/API tests and record actual interaction evidence; no production deployment is implied.

## Technical Context / Test Plan

Read [the epic](../_epic.md) and [its spirit](../spirit.md). Preserve server-side investment/spending isolation throughout this task. Reuse existing project test directories and synthetic/redacted fixtures; put substantive reports in `artifacts/` prefixed `INV-08` and link them from this log when created. Implementation tasks consume frozen tests; verification tasks require a verifier other than the implementer and actual source-commit evidence.

## Execution Log

- 2026-11-10: Task specified for the staged investment-visibility epic. Not started; no implementation, provider validation, failing-test baseline or independent verification claimed.
- 2026-11-18: GPT-5.6-Luna implemented the M3 summary contract and Investments route. Focused backend suite passed 34 tests. Typecheck was attempted but exceeded the 497 MiB tool bound; rerun with constrained tooling is required during independent verification. Source commit follows.
- 2026-11-18: Added native keyboard-reachable tax/account/date filters to the route before independent verification completed; verifier must re-check source commit.
- 2026-11-28: User preview feedback: holdings displayed provider security IDs instead of readable labels. Added joined security name/ticker/type and holding-level cost basis to summary; UI shows account identity and unavailable fallbacks, without inferring fund exposure or treating basis as contributions. New regression baseline: 4 failures (missing metadata); implementation: 18 targeted backend tests pass including visibility and isolation. Existing frozen tests unchanged. Preview-only update; no live provider calls or production changes. Independent re-verification of this follow-up not claimed.
- 2026-11-29: Cleanup verification of holding-details follow-up: 47 focused backend tests passed (metadata, visibility, ingestion, ingestion regressions, review regressions, isolation); frontend `npm run typecheck` passed; roadmap scanner 0 issues and `git diff --check` clean. Existing preview built assets include the new fields; HTTP checks succeed. Full frontend/backend suites remain authoritative GitHub Actions checks, not claimed as locally rerun. No independent release approval or production rollout implied.
- 2026-12-30: Added an Investments activity table for Plaid-reported buys, sells and other events, with security, quantity, price, fees, account, date and paginated scope filters. A user-initiated Plaid history request preserves previous activity when omitted by an incomplete historical response. The UI displays the last requested window without claiming complete provider history. This is branch-only and still requires the independent M3 review.
