# VibeLedger · Trustworthy spending with Plaid alone

**Requirements and implementation plan · 28 December 2026**  
[Reviewed main at c06270f](https://github.com/lpietrobon/VibeLedger/tree/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6) · Proposed epic 070 · No changes published or deployed

## Decision

Add **Data Health** as the single page listing all open accounting issues and all check results. Keep the existing ledger, matcher, review controls and test suite. Make **what a posting contributes** a separate decision from **whether the other side has arrived**. Apply that decision across the household before filtering the chart. Show the user which amounts are unresolved and why. Use Plaid as the sole financial data source. No statements, uploads, manual balances or recurring reconciliation chores.

Start with a small maintenance release to stop unchanged syncs and routine edits from changing decisions. Then deliver one integrated card-payment and review workflow. Add balance and coverage warnings once the core ledger is dependable. The initial release must work with the existing Plaid connection, even where optional Liabilities data is unavailable.

**The release test** is a $10 purchase and a $20 purchase followed by a $30 repayment of the household's own card. The timeline, cumulative chart and summary show $30 of spending and $0 income. The checking register shows the $30 debit. If the card receipt is late, the app explains what is still open. It must be impossible to pass this test simply by losing the debit.

## 1 · What the repository already tells us

The [September PI-06 investigation](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/docs/roadmap/epics/020-product-integrity/artifacts/PI-06-card-payment-sankey-audit.md) recorded eight positive payment-category entries in a historical 90-day window. Five had an opposite entry posted two to four days earlier. Three had no visible counterpart. Subsequent work added reverse-order support. The three missing counterparts remain a distinct design case. **Those historical figures do not measure today's error.** The user's new observation establishes a symptom. The exact current cause and dollar impact require an audit against the locally held Plaid history.

| Check on a clean local copy | Result |
|---|---|
| Repository coverage | 322 tracked files matched the Git tree. Scanned all 318 text files, parsed Python source and traced the relevant execution paths. Four PNG assets were inventoried. The ZIP includes a file-level index. |
| Existing backend | 338 tests passed, 87.42% combined coverage against the 81.34% gate. |
| Existing frontend | 99 tests in 19 files passed. Typecheck and production build passed. |
| Existing roadmap | 5 epics, 60 tasks, scanner reported zero issues. Status and current implementation sometimes differ. |
| Separate proposed regression suite | 3 controls passed and 6 cases failed. The failures below are intentionally selected counterexamples, with no estimate of production incidence. |
| Additional isolated probes | Five probes verified the behaviors listed in §7, including stale ID reuse and imprecise scope. |

The separate tests ran with synthetic data against the same backend. No live deployment, private ledger, real Plaid requests or production browser session were used. The review covers tracked main and the overlap of [open investment PR #27](https://github.com/lpietrobon/VibeLedger/pull/27). Recheck the branch immediately before implementation.

| Failure reproduced | Why the current behavior is possible | Planned owner |
|---|---|---|
| Six-day repayment yields $60 spend and $30 income | Report defaults to sign if no confirmed pair. | SI-04 to SI-06 |
| A tentative pair turns a refund into income | Refund detection skips even unconfirmed pairs. | SI-02 |
| Two unrelated external movements disappear | Broad provider transfer labels qualify two equal entries for automatic exclusion. | SI-04 |
| Same facts produce different totals by arrival order | Existing automatic pairs can survive a new equally plausible competitor. | SI-04 |
| A corrected $10 duplicate still appears in the SQL view | The inner duplicate ID shadows the intended outer transaction ID. The tested API result was correct. | SI-02 |
| Replaying $12.34 erases a manual confirmation | Incoming floats differ from stored decimals during source-change checks. | SI-02 |

## 2 · Requirements and accounting policy

| ID | Required behavior | Observable acceptance |
|---|---|---|
| R1 | Plaid-only inputs. Review choices are optional interpretations of imported records. | No external files, manual amounts, new provider, extra subscription or monthly user step required. Closing a review leaves the app usable. |
| R2 | Count each distinct posted purchase once on posting date, with signed refunds on refund date. Keep separate charges for fees and interest. | Two legitimate identical purchases survive. Confirmed duplicate copies, removed records and pending authorizations never affect realized totals. A statement balance never becomes a transaction. |
| R3 | A verified own-account movement is neutral on each side, independent of matching status and filters. | A Nov 30 debit with a Dec 2 receipt adds zero spending and income on each day, in either account and across both. Both remain in the register. |
| R4 | Expose genuine uncertainty in both directions. | Gross unresolved outgoing and incoming amounts are shown separately with count, reason, current treatment and evidence. Known missing history has unknown magnitude. No artificial zero or inferred spending. |
| R5 | Keep suggestions, manual review, economic treatment and reconciliation independent. | A tentative match or a bulk Reviewed toggle changes no amounts. A resolved issue disappears everywhere. New contrary evidence can reopen it. |
| R6 | Rebuild deterministically and publish coherent results. | Same final facts and human decisions give the same contributions after retries, pagination, no-change syncs, relinks where identity is proven and valid permutations of item arrival. No intermediate success on validation failure. |
| R7 | See all issues and passing checks in Data Health. Resolve once through existing UI. | Every count opens the exact evidence, including later pages. Every exclusion can be explained and reversed. User can leave issues unresolved, without being asked for new financial facts. |
| R8 | Independently check accounting, freshness and coverage. | Invalid writes roll back. Ambiguity is provisional. Unavailable corroboration is unverified. A successful sync alone does not certify completeness. |
| R9 | Preserve local privacy and compatibility. | Existing credentials, authenticated API, URLs, labels saved by the user, raw activity and export sign conventions survive. No sensitive diagnostics on public health or in uploaded CI logs. |

### Decision rules for the first release

Implement this table as one server policy. Match suggestions and warning signals are independent of the resulting disposition.

| Evidence | Spend and income | Follow-up |
|---|---|---|
| Ordinary merchant purchase, including uncategorized | Positive spending | No accounting issue just because unread or uncategorized. |
| Supported refund or separate posted fee | Refund reduces spending. Fee adds spending. | Preserve existing refund handling and original-category logic. Conflict with transfer evidence requires review. |
| Verified internal movement, including a user-confirmed one-sided payment to own card | Zero on each leg | Show matched, awaiting counterpart or outside observed history separately. If there is no card history, disclose that purchases may be missing. |
| Explicit provider card-payment signal in a compatible direction, no proven ownership or unresolved conflicting evidence | Keep outside ordinary totals as unresolved. Show full gross exposure and a provisional label. | Debit and credit tracked separately. A delayed credit is never silently converted into salary. No automatic pairing on this evidence alone. |
| Generic transfer tag, amount coincidence, payment word or category rule alone | Retain normal treatment unless stronger independent evidence changes it | May flag for review. Do not hide an external payment or receipt. Mere candidate creation has no effect. |
| Pending, removed or suppressed duplicate | No realized contribution | Keep traceability through existing source/correction mechanisms. |

Additional constraints:

- Resolve explicit decisions and active corrections first. Reject incompatible actions or show the conflict with a reversible choice. Never suppress the same cent twice. Do not restore the legacy invisible transfer override.
- For automatic pairing require distinct eligible linked accounts, known equal currency, exact opposite cents, unique mutual match, compatible direction and affirmative evidence of one movement. Two specific compatible card-payment details, a verifiable shared reference, or a narrowly authorized route can qualify. Preserve the existing bounded card exception with its independent date evidence. Ties and conflicting merchant/refund evidence prevent automation.
- Keep the normal three-day search, existing four-day reverse-card exception and manual validation boundaries initially. A broader search may surface additional suggestions. It must never relax the automatic decision rule. The six-day forward example already passes manual validation. Expose that capability in the UI.
- For the first six-day fixture without an approved route, expect $30 spend, $0 income, $30 unresolved outgoing and $30 unresolved incoming. After confirmation expect the same spend/income and zero unresolved. A single leg becomes neutral only through an explicit decision or an independent, stable destination identifier linking it to an owned account. Existing two-sided name signatures cannot prove a missing destination. If the card is unobserved, never estimate its underlying purchases from the payment.
- Card payments can be partial, carry old debt or be reversed. Never match to the sum of purchases. Combined principal and interest, split settlements and FX remain explicit exceptions if not supportable. Keep existing unsupported-currency safeguards.
- A review decision applies to that event. Reuse of a route requires a separate opt-in tied to stable account identities, direction and sufficiently specific descriptors. Automatic decisions never train more rules. Preserve old human confirmations as individual decisions. Do not infer consent to future automation from them.

## 3 · Implementation sequence

| Delivery | Work | Dependency and exit |
|---|---|---|
| A · Stabilize | SI-01 records the policy changes and independent fixtures. SI-02 fixes replay, refund, duplicate-view and edit defects, exact account filtering and stale confirmations. | Start now. Can ship the narrow fixes after independent checks. Keep the payment incident open. |
| B · Correct classification and review | SI-03 extends safe publication. SI-04 makes the matcher deterministic. SI-05 implements one contribution calculation and its review decisions. SI-06 builds Data Health and connects existing actions. | Keep the new behavior off the live reporting path until reviewed end to end. Compare current and proposed results locally. |
| C · Verify and release | SI-07 adds Plaid-only runtime checks. SI-08 performs independent acceptance, migration rehearsal and release decision. | Ship when all blocking checks pass, gross changes are explained and every unresolved amount is visible. |
| Optional follow-up | SI-09 evaluates Plaid Liabilities as corroboration only. | No dependency from A–C. No product enablement or spend is authorized by this plan. |

Each task in the companion roadmap contains specific files, acceptance tests and dependencies. For each behavioral change, freeze expected values independently before implementation. Keep intentionally failing probes outside the normal green CI path until their corresponding fix lands. No permanent expected failures or coverage reductions.

### How to change the old policy without losing its safeguards

- **CF-02, CF-10, PI-19/20 and the spending accuracy suite.** Preserve the weak-candidate fixtures showing that suggestions alone do nothing. Add paired fixtures differing only in strong economic evidence. Update explicit expectations for unresolved card activity, assuming the new evidence threshold is met. Preserve the old expected amounts in a policy-delta log.
- **PI-27/28.** Split automatic positives from generic labels. Keep same-bank, cross-bank, checking, card and wallet coverage. Give positive cases real route evidence. Add opposite external transactions as negative controls. Never force a checking-only account whitelist.
- **PI-30 and the PI-31 test module.** Preserve bounded references and reverse-date evidence. Require opt-in for learned route reuse and test revocation. The existing “one-sided” case still requires two transactions. A missing leg is a separate case.
- **PI-12 and FI-06.** Reference the existing integrated verification, whose final visual check remains open. Reuse its wide/narrow and keyboard evidence on the same tested revision. Record that this epic covers the spending portion of the deferred reconciliation-center idea. Avoid creating another review product.

## 4 · Consolidation map

Paths below are relative to the [pinned tree](https://github.com/lpietrobon/VibeLedger/tree/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6). The companion inventory records every tracked path and revision. The following changes are the implementation scope.

| Existing owner | Reuse and extend | Avoid |
|---|---|---|
| [Plaid client](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/services/plaid_client.py#L95-L187), sync_service.py, scheduler.py | Keep page collection, normalized source payload, snapshots, sync guard and existing manual/scheduled entry points. Normalize money at ingestion. Run the same finalization after incremental, historical, no-change and affected manual writes. | Second importer, daemon or cursor. |
| [Transaction models](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/models/models.py), schema_patches.py | Keep source IDs, TransactionAnnotation, fingerprints, TransferPair, RejectedTransferPair, DuplicateCorrection, SyncState, SyncRun and AccountBalanceSnapshot. Add nullable, versioned evidence for explicit choices and a small revision counter where needed. Preserve the existing startup migration pattern. | A second ledger, universal event store or manually populated reconciliation table. |
| [Accounting](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/services/accounting.py#L123-L157), [effective_transactions](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/db/schema_patches.py#L218-L314) | Generate one SQLAlchemy contribution expression for API and SQL view. Reuse the existing currency SQL compilation pattern. Keep existing helpers as wrappers. Test the actual generated view. | Handwritten parallel CASE statements, chart-side filtering or view-only fixes. |
| [Transfer detector](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/services/transfer_detector.py#L392-L561) and transfer endpoints | Keep equal/opposite validation, mutual uniqueness, rejection memory, manual pairing, direction exceptions and evidence. Separate candidate scope from automatic approval. Protect intentional decisions before rebuilding derived pairs. | Another matcher or blanket exclusion by amount, name, bank or category. |
| refund_detector.py, duplicate_corrections.py, category_resolver.py, category_catalog.py | Protect explicit refund/external decisions, keep existing same-account duplicate reversal and category inheritance. Require affirmative identity before suppressing duplicates. | Inventing a “Transfer” reporting category as the sole control or merging accounts by mask. |
| [Overview](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/frontend/src/routes/index.tsx#L159-L188), Transactions, Spending, Transfers and Accounts | One derived set of issue reasons. Data Health lists all findings, Overview provides a shortcut, Transactions provides evidence, Transfers handles pairs, Accounts shows freshness and coverage. Reuse existing sheets, forms and cache invalidation. | A second Review page, a second issue database, or another editable review checkbox. |
| search_query.py, accountScope.ts, dateRange.ts, categoryDrilldown.ts, lib/api/client.ts and types.ts | Add exact ID parameters and a structured issue filter to existing calls. Preserve ordinary text search, current date semantics and working deep links. Use server totals, stable paging and ID-based links. | New filter language, name-based account scoping or client-side counts from a truncated list. |
| Analytics routes, recurring_detector.py, timeline_spikes.py, Insights and transactionCsv.ts | Feed the same eligible rows to summaries, trends, day detail, spikes, category movers, Sankey and recurring inputs. Preserve raw activity CSV sign and visible-row scope. Clearly distinguish raw and spend-filtered export. | A second aggregation algorithm, or claiming loaded rows represent the whole ledger. |
| analytics/ scripts, deployment and CI | The three standalone scripts read raw transactions. Label reconstructed balances and gross account movement as diagnostics. Retire or align category_charts.py before treating it as a spending report. Retain deploy doctor, backups, existing workflow and coverage gate. | Using a reconstructed balance as independent validation, introducing a second CI pipeline or exposing financial diagnostics under public /health. |

### Exact write and read contracts

1. **Source integrity.** Convert incoming amount to exact validated decimal before comparison, including replay. Reject unsupported precision, invalid or conflicting currency for affected aggregates. Use exact integer cents internally for contributions and checks, converting only at compatible API boundaries. Avoid a big-bang rewrite of stored balances. Validate any backfill against existing USD data and preserve raw evidence.
2. **One decision path.** Reuse single-row annotation handling for explicit “own payment”, “external transaction” and reset choices, with decision origin, reason, source version and undo. Store only explicit decisions as authoritative overrides. Derive automatic status and issue reasons. Never infer financial action from ordinary notes, merchant/category edits or review flags. Block conflicting final roles in both write directions in SI-02. A candidate overlapping a recognized refund cannot be confirmed until explicitly resolved. A confirmed transfer cannot silently acquire refund status. Keep manual confirmation of a pair distinct from authorizing a route.
3. **Safe updates.** Make current evidence for both endpoints part of confirm, reject, reverse and other monetary edits. Validate under the same write transaction. A changed endpoint or stale decision returns a conflict and refreshes the evidence. An old client missing required preconditions must refetch. A reused integer ID is insufficient. Reuse revision/precondition logic across the API, especially during a PWA update.
4. **Atomic reporting.** Refactor helpers that commit internally into flush-only paths under one caller-owned transaction. Reuse the existing nested rollback and failed-run recording. Advance incremental cursor, balances, source changes, derived decisions, validated revision and success together per item. Preserve historical sync's additive behavior and unchanged cursor. Include re-detection, unlink, relink, corrections, refunds, rules affecting evidence and manual actions. Keep whole-household matching even on a single-item refresh. Distinguish partial multi-item success from complete refresh. An item failure leaves its previous accepted data visible with the time and reason.
   **Remote unlink is a separate operation.** The current [item removal path](https://github.com/lpietrobon/VibeLedger/blob/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6/app/api/routes.py#L369-L443) attempts remote removal before local cleanup and continues after a remote error. Persist pending removal first and suspend refresh for that item. If Plaid succeeds and local cleanup rolls back, retry only the local cleanup. On failed or uncertain remote removal, surface incomplete revocation and preserve a secure retry path. If local deletion already completed and retry credentials are unavailable, explicitly report remote revocation unverified. Never restore active status from a backup without checking the connection. Test these states with mocks only.
5. **Consistent reading.** Compute gross unresolved totals from the posted, deduplicated base before filtering recognized spend. Carry scope, revision, known coverage, counts and separate unresolved amounts in existing reporting envelopes. For list responses preserve shape and use a response header for revision if needed. Refetch mixed revisions before combining panels. An unresolved-only period remains visibly provisional. Do not fabricate zero spending or confident comparisons across missing data.
6. **One scope.** Accept numeric account_ids on Transactions and Transfers using existing parameter conventions. AND an explicitly typed account search with that scope. Reconcile globally, then select rows by exact IDs and posted dates. A pair appears once when either endpoint is in scope. Show the other endpoint for context, counting only in-scope exposure. For charts without scope support, implement it or explicitly label all accounts. Preserve all-time housekeeping counts separately from selected-period amounts.

## 5 · What users will experience

### Data Health · all accounts and all open issues

Give Data Health a permanent navigation link with an open-issue count. Default to the whole household and all recorded periods, independent of the current Spending filters. Show the last evaluation time and reporting revision. Keep the check summary visible when there are no open issues.

**Example · 2 open issues · 3 checks passed · 1 unverified**

| Check | Result |
|---|---|
| Ledger integrity | 🟢 Passed |
| Spending totals agree with transaction detail | 🟢 Passed |
| Duplicate checks | 🟢 Passed |
| Transfer reconciliation | 🟠 1 open payment |
| Account sync | 🔴 1 failed connection |
| Balance comparison | ⚪ Unverified · bank cutoff unavailable |

| Open issue | Impact | Action |
|---|---|---|
| Savings sync failed yesterday | Recent activity may be missing | Open Accounts |
| Checking debit may be a card repayment | $30 unresolved outgoing | Review payment |

**Issue list.** Include transaction, pair, account, connection, coverage and system failures even when no transaction exists. Show severity, age, reason, affected records, known impact or unknown, and a next action. Sort failures first, then impact and age. Offer type, severity and account filters with an obvious reset. Count each issue once by stable subject and reason across surfaces. Never add repeated exposures together. Link to exact evidence and existing controls, then return to the same list. Ordinary unread transactions stay out. A system error offers diagnostics or retry.

**Check results.** Show every configured check with text and icon, scope, last run and an expandable explanation. Green requires a successful current run with sufficient evidence for the stated scope. Distinguish failures, review warnings, partial coverage, stale results, unavailable checks and checks never run. An empty issue list alone cannot earn green. A failed refresh retains the last good figures with a stale label and the current failure visible.

**Implementation.** Add an authenticated /analytics/data-health read endpoint for summary, per-check results and paged issues from the shared validators. Keep operational /health free of financial data. Include failed attempts from sync diagnostics even when publication rolled back. Resolve through the same actions used elsewhere.



**Example with the two purchases and a delayed payment**

> **$30 recorded spending · Provisional**  
> $30 outgoing requires review. Your checking account shows a possible payment to a card. The other side has not arrived.  
> **Review transaction**

- **Overview** retains Needs attention. Show actionable exceptions first. Unreviewed and Uncategorized remain ordinary housekeeping filters. Count distinct affected transactions once, with pair counts separately labeled. An issue can have multiple reasons.
- **Spending** exposes period-specific amounts next to the total. The link opens flagged records even when excluded from spending. It must not append the existing spend-only filter to that link. The normal chart drill-down still shows exactly what contributed.
- **Transactions** renames the old toggle to Unreviewed. A distinct Needs review filter uses derived reasons. Keep the current single and bulk Reviewed actions. A row may be reviewed and still require an accounting decision. Show evidence, treatment, and projected change before acting.
- **Resolution** offers existing pair confirmation, pair rejection, one-leg own-payment or external classification, reversal and leave unresolved. Show a second record via exact IDs, even across billing months. Reuse POST /transfers for manual pairing. Only offer remembering a route when it is narrowly identifiable. Refresh all affected totals through invalidateLedger. A stale action shows new evidence without applying the old choice.
- **Failure** leaves the last valid committed figures and timestamp visible, or shows unavailable if no valid result exists. Give the user a retry where appropriate. A broken accounting check is an application fault, never a prompt to invent a balancing transaction. Keep detail in authenticated local diagnostics.

## 6 · Validation and rollout

| When | Check | Response |
|---|---|---|
| Every consequential write | Posting assigned once, no duplicate role, valid currency and sign, unique pair membership across both endpoints, signed cents conserved. Both internal legs contribute zero individually. | Roll back on structural failure and record a safe reason separately. |
| After sync or edits | Independent scan for payment evidence leaking into spending/income, suspicious exclusions, conflicted refunds, old unmatched movements, overlapping account histories and past-period changes. | Rank by absolute gross exposure and age. The scan supplies evidence, never changes totals by itself. |
| On report assembly | Same revision and exact accounts/dates. Spend and income separately match full paginated evidence and category totals. Preserve negative-spend days and comparison boundaries. | Retry mixed revisions. If inconsistent, withhold the affected result. Test full cross-screen parity in CI rather than calling every endpoint on each sync. |
| As observations accumulate | Using signed Plaid amount a, predict closing cash as opening cash minus sum(a), debt owed as opening debt plus sum(a). Include internal movements. Compare only aligned posted cutoffs and currency. | A cached snapshot with an unknown cutoff is unverified. Surface persistent residuals as warnings after refresh. Never infer a missing transaction or silently adjust a balance. |
| Optional corroboration | Where supported, compare Plaid's latest statement balance, date and last payment metadata against posted history. | A missing value stays unknown. No fallback data entry. A match alone never proves correct spending or complete coverage. |

**Plaid constraints.** A pending removal and its replacement may be delivered on different pages. Complete the batch and retry a pagination mutation from the initial cursor. Existing account snapshots are one observation per account per day, overwritten on another same-day pull. The local pull timestamp is not a certified bank cutoff. Liabilities is a separate capability. Check product entitlement, institution coverage, costs and link implications before considering enablement. See [transaction states](https://plaid.com/docs/transactions/transactions-data/), [sync errors](https://plaid.com/docs/errors/transactions/), [cached balances](https://support.plaid.com/hc/en-us/articles/15197235844119-Why-is-an-Item-s-balance-out-of-date) and [Liabilities](https://plaid.com/docs/api/products/liabilities/).

### Independent acceptance and rollback

1. Keep the existing CI workflow. Recheck the baseline, add literal per-ID fixtures to the existing suites, use a small deterministic permutation matrix and inject failures at each publication stage. Do not require a new testing framework. Run the full backend, frontend typecheck/tests/build and roadmap checks. Verify desktop, narrow-screen and keyboard use separately.
2. Start with synthetic data. Then use a consistent local SQLite backup to create separate old/new scratch copies. Never run startup patches or correction-list handlers against the live ledger for the comparison. The current duplicate list handler can commit changes. Disable sync and outgoing calls on copies. Run the full available history, including the reported incident window, without exporting private rows.
3. Diff by stable source identity, account, date and reason. Report old and proposed gross expenses, income, unresolved debits and credits, changed exclusions and retroactive changes. Inspect both newly excluded and newly included records. All changes must have evidence or remain visibly unresolved. No unexplained automatic exclusions. A net-zero difference is insufficient.
4. Require independent sign-off on policy replacements, old and new data migrations, no silent loss of human decisions, a tested backup restore, and the user's $10/$20 case. Do not label the past ledger corrected before local verification. Compare PWA/API versions on upgrade. Roll back with the previous compatible build and verified database backup in a controlled no-write window. Preserve subsequent user decisions if writes resumed.
5. Monitor unresolved outgoing and incoming dollars, oldest pending issue, new exclusions, stale items, unsupported scope, review reversals and impacts on earlier months separately. No automatic account collapsing, no mandatory manual reconciliation and no claim of perfect source completeness.

## 7 · Independent critic's changes

The five reproducible probes are (1) duplicate account names, (2) an unrelated selected account inheriting a pending count, (3) confirmation after pair ID reuse, (4) the review-only edit payload and (5) widening candidate search. These are separate from the nine initial regression cases. The final two safety additions below came from the second review of this plan and are proposed tests.

| Challenge | Confirmed finding or resulting decision |
|---|---|
| Could the displayed evidence be for a different account? | A synthetic Checking search returned rows from Checking Plus too. An unrelated selected account also inherited a pending pair count. Move exact IDs and scoped counts into release A. |
| Could a stale click affect another transaction? | Rebuilding suggestions reassigned the ID of a $30 pair to a $50 pair. The old confirmation request succeeded. Require endpoint and version preconditions before enabling rebuilds. |
| Could a housekeeping edit change economic evidence? | Replaying the current sheet payload changed a provider-confirmed refund reason to manual. Send only edited fields and preserve evidence origin across relinks. |
| Does a wider search change accounting? | A six-day example was manually eligible but initially unpaired. Searching over 14 days auto-confirmed it. Separate search radius from authority to exclude. |
| What happens when a suggestion overlaps a refund? | Add bidirectional write guards in SI-02, before publishing the refund fix. |
| Can a database transaction undo remote unlink? | No. SI-03 explicitly separates remote outcomes from local retry and tests failed revocation. |
| Are we duplicating the product? | Add one Data Health index. Reuse Overview, Transactions, Transfers and Accounts, their query cache and existing validators. Keep review reasons derived. Defer a route editor, separate issue storage and new Plaid products. |

**Handoff.** The companion ZIP contains only proposed roadmap files, marked planned or todo, plus the inventory and this decision record. It reserves 070 because the open investment branch already uses 060. Rebase onto the actual integration target, review conflicts in account domains, dates and sync, and regenerate the repository's two indexes with its scanner. No branch, pull request, database migration or bank connection was changed.
