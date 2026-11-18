# Registry (generated — do not edit by hand)

_Last scan: 2026-12-29T18:50:32+00:00_

Read `_blocked.md` before selecting work. A todo task is ready only when all
dependencies are done; a blank assignment means unassigned.

## Epics

| id | title | status | rev | owner |
|---|---|---|---|---|
| [010-trustworthy-cashflow](epics/010-trustworthy-cashflow/_epic.md) | Trustworthy cashflow across linked accounts | done | 3 |  |
| [020-product-integrity](epics/020-product-integrity/_epic.md) | Product integrity and cleanup | in-progress | 3 |  |
| [030-inspectable-aggregates](epics/030-inspectable-aggregates/_epic.md) | Inspectable aggregates | in-progress | 1 |  |
| [040-timeline-spike-attribution](epics/040-timeline-spike-attribution/_epic.md) | Timeline spike attribution and direct investigation | in-progress | 1 |  |
| [050-shared-date-range-semantics](epics/050-shared-date-range-semantics/_epic.md) | Shared date selection and deterministic comparison semantics | in-progress | 1 |  |
| [060-investment-visibility](epics/060-investment-visibility/_epic.md) | Investment account visibility and trustworthy performance | in-progress | 3 | charlie |
| [070-spending-integrity](epics/070-spending-integrity/_epic.md) | Trustworthy spending and review with Plaid alone | in-progress | 2 | Codex |

## Tasks

| id | epic | status | deps | assigned | title |
|---|---|---|---|---|---|
| [CF-01](epics/010-trustworthy-cashflow/tasks/CF-01.md) | 010-trustworthy-cashflow | done |  | coordinator | Audit existing behavior and establish the baseline |
| [CF-02](epics/010-trustworthy-cashflow/tasks/CF-02.md) | 010-trustworthy-cashflow | done | CF-01 | coordinator | Define accounting expectations with worked examples |
| [CF-03](epics/010-trustworthy-cashflow/tasks/CF-03.md) | 010-trustworthy-cashflow | done | CF-01 |  | Review the spending and reconciliation experience |
| [CF-04](epics/010-trustworthy-cashflow/tasks/CF-04.md) | 010-trustworthy-cashflow | done | CF-01, CF-02 | coordinator | Establish focused regression fixtures and coverage checks |
| [CF-05](epics/010-trustworthy-cashflow/tasks/CF-05.md) | 010-trustworthy-cashflow | done | CF-02, CF-04 |  | Harden transaction identity and synchronization |
| [CF-06](epics/010-trustworthy-cashflow/tasks/CF-06.md) | 010-trustworthy-cashflow | done | CF-02, CF-04 |  | Make transfer reconciliation conservative and durable |
| [CF-07](epics/010-trustworthy-cashflow/tasks/CF-07.md) | 010-trustworthy-cashflow | done | CF-02, CF-04 |  | Unify posted cashflow totals and transaction evidence |
| [CF-08](epics/010-trustworthy-cashflow/tasks/CF-08.md) | 010-trustworthy-cashflow | done | CF-03, CF-07 |  | Make spending charts and drill-downs tell the same story |
| [CF-09](epics/010-trustworthy-cashflow/tasks/CF-09.md) | 010-trustworthy-cashflow | done | CF-03, CF-05, CF-06, CF-07 |  | Finish existing transaction review and recurring workflows |
| [CF-10](epics/010-trustworthy-cashflow/tasks/CF-10.md) | 010-trustworthy-cashflow | done | CF-05, CF-06, CF-07 |  | Independently verify accounting and reconciliation |
| [CF-11](epics/010-trustworthy-cashflow/tasks/CF-11.md) | 010-trustworthy-cashflow | done | CF-08, CF-09, CF-10, CF-14 |  | Independently verify the user-facing cashflow story |
| [CF-12](epics/010-trustworthy-cashflow/tasks/CF-12.md) | 010-trustworthy-cashflow | done | CF-10, CF-11 |  | Review maintainability and verify final test coverage |
| [CF-13](epics/010-trustworthy-cashflow/tasks/CF-13.md) | 010-trustworthy-cashflow | done | CF-12 |  | Prepare the verified handoff for user redeployment |
| [CF-14](epics/010-trustworthy-cashflow/tasks/CF-14.md) | 010-trustworthy-cashflow | done | CF-07, CF-08, CF-10 |  | Show net refund credits in cashflow allocation |
| [PI-01](epics/020-product-integrity/tasks/PI-01.md) | 020-product-integrity | done |  |  | Retire the legacy Streamlit application |
| [PI-02](epics/020-product-integrity/tasks/PI-02.md) | 020-product-integrity | done | PI-13 |  | Make category summary drilldowns consistent |
| [PI-03](epics/020-product-integrity/tasks/PI-03.md) | 020-product-integrity | done |  |  | Define the manual duplicate-correction contract |
| [PI-04](epics/020-product-integrity/tasks/PI-04.md) | 020-product-integrity | done | PI-03, PI-15 | pi04_duplicate_implementation | Implement durable duplicate relationships and accounting exclusion |
| [PI-05](epics/020-product-integrity/tasks/PI-05.md) | 020-product-integrity | done | PI-16, PI-17 |  | Add the duplicate correction and reversal workflow |
| [PI-06](epics/020-product-integrity/tasks/PI-06.md) | 020-product-integrity | done |  |  | Diagnose credit-card-payment contributions in Sankey |
| [PI-07](epics/020-product-integrity/tasks/PI-07.md) | 020-product-integrity | done | PI-06, PI-19 |  | Resolve the diagnosed card-payment Sankey gap |
| [PI-08](epics/020-product-integrity/tasks/PI-08.md) | 020-product-integrity | done | PI-21 |  | Improve Sankey label readability |
| [PI-09](epics/020-product-integrity/tasks/PI-09.md) | 020-product-integrity | done | PI-06 |  | Explore a simpler common-case Sankey composition |
| [PI-10](epics/020-product-integrity/tasks/PI-10.md) | 020-product-integrity | done | PI-07, PI-08, PI-09, PI-23 |  | Implement the simpler Sankey composition |
| [PI-11](epics/020-product-integrity/tasks/PI-11.md) | 020-product-integrity | done | PI-25 |  | Standardize ordinary textual date formatting |
| [PI-12](epics/020-product-integrity/tasks/PI-12.md) | 020-product-integrity | todo | PI-01, PI-14, PI-16, PI-18, PI-20, PI-22, PI-24, PI-26, PI-29 |  | Independently verify the integrated product-integrity work |
| [PI-13](epics/020-product-integrity/tasks/PI-13.md) | 020-product-integrity | done |  |  | Pin category drilldown semantics with failing tests |
| [PI-14](epics/020-product-integrity/tasks/PI-14.md) | 020-product-integrity | done | PI-02 |  | Independently verify category drilldown TDD compliance |
| [PI-15](epics/020-product-integrity/tasks/PI-15.md) | 020-product-integrity | done | PI-03 |  | Pin duplicate-accounting and lifecycle behavior with failing tests |
| [PI-16](epics/020-product-integrity/tasks/PI-16.md) | 020-product-integrity | done | PI-04 |  | Independently verify duplicate accounting TDD compliance |
| [PI-17](epics/020-product-integrity/tasks/PI-17.md) | 020-product-integrity | done | PI-16 |  | Pin duplicate-correction interaction behavior with failing tests |
| [PI-18](epics/020-product-integrity/tasks/PI-18.md) | 020-product-integrity | done | PI-05 |  | Independently verify duplicate-correction UI TDD compliance |
| [PI-19](epics/020-product-integrity/tasks/PI-19.md) | 020-product-integrity | done | PI-06 |  | Pin the diagnosed card-payment Sankey regression with failing tests |
| [PI-20](epics/020-product-integrity/tasks/PI-20.md) | 020-product-integrity | done | PI-07 |  | Independently verify the card-payment Sankey correction |
| [PI-21](epics/020-product-integrity/tasks/PI-21.md) | 020-product-integrity | done |  |  | Pin Sankey readability and accessibility cases before visual changes |
| [PI-22](epics/020-product-integrity/tasks/PI-22.md) | 020-product-integrity | done | PI-08 |  | Independently verify Sankey readability TDD compliance |
| [PI-23](epics/020-product-integrity/tasks/PI-23.md) | 020-product-integrity | done | PI-07, PI-09, PI-22 |  | Pin the accepted Sankey composition with failing tests |
| [PI-24](epics/020-product-integrity/tasks/PI-24.md) | 020-product-integrity | done | PI-10 |  | Independently verify Sankey composition TDD compliance |
| [PI-25](epics/020-product-integrity/tasks/PI-25.md) | 020-product-integrity | done |  |  | Pin current-year-aware date formatting with failing tests |
| [PI-26](epics/020-product-integrity/tasks/PI-26.md) | 020-product-integrity | done | PI-11 |  | Independently verify date-formatting TDD compliance |
| [PI-27](epics/020-product-integrity/tasks/PI-27.md) | 020-product-integrity | done | PI-20 |  | Pin generic high-confidence transfer reconciliation with failing tests |
| [PI-28](epics/020-product-integrity/tasks/PI-28.md) | 020-product-integrity | done | PI-27 |  | Automatically reconcile high-confidence linked-account transfers |
| [PI-29](epics/020-product-integrity/tasks/PI-29.md) | 020-product-integrity | done | PI-28 |  | Independently verify generic transfer auto-reconciliation |
| [PI-30](epics/020-product-integrity/tasks/PI-30.md) | 020-product-integrity | done | PI-28 |  | Pin variable-description confirmed-route reconciliation with failing tests |
| [INSP-01](epics/030-inspectable-aggregates/tasks/INSP-01.md) | 030-inspectable-aggregates | done | PI-14 |  | Establish the shared spending-category drilldown contract |
| [INSP-02](epics/030-inspectable-aggregates/tasks/INSP-02.md) | 030-inspectable-aggregates | todo | INSP-01 |  | Drill from expanded Sankey categories into Activity |
| [INSP-03](epics/030-inspectable-aggregates/tasks/INSP-03.md) | 030-inspectable-aggregates | todo | INSP-01 |  | Drill from month-over-month movers into current-period Activity |
| [INSP-04](epics/030-inspectable-aggregates/tasks/INSP-04.md) | 030-inspectable-aggregates | todo | INSP-02, INSP-03 |  | Independently verify aggregate-to-Activity parity |
| [SPK-01](epics/040-timeline-spike-attribution/tasks/SPK-01.md) | 040-timeline-spike-attribution | in-progress | INSP-01 | Codex | Inventory time-series evidence and freeze anomaly semantics |
| [SPK-02](epics/040-timeline-spike-attribution/tasks/SPK-02.md) | 040-timeline-spike-attribution | todo | SPK-01 |  | Pin spike detection and attribution with failing backend contract tests |
| [SPK-03](epics/040-timeline-spike-attribution/tasks/SPK-03.md) | 040-timeline-spike-attribution | todo | SPK-02 |  | Implement deterministic timeline spike analysis from canonical ledger |
| [SPK-04](epics/040-timeline-spike-attribution/tasks/SPK-04.md) | 040-timeline-spike-attribution | todo | SPK-01 |  | Pin timeline tooltip and transaction drilldown with failing frontend tests |
| [SPK-05](epics/040-timeline-spike-attribution/tasks/SPK-05.md) | 040-timeline-spike-attribution | todo | SPK-03, SPK-04 |  | Connect timeline annotations and one-action exact-evidence investigation |
| [SPK-06](epics/040-timeline-spike-attribution/tasks/SPK-06.md) | 040-timeline-spike-attribution | todo | SPK-05 |  | Independently verify spike mathematics, usability and source-point parity |
| [TIME-01](epics/050-shared-date-range-semantics/tasks/TIME-01.md) | 050-shared-date-range-semantics | in-progress |  | Codex | Inventory date-filtered surfaces and settle an explicit date/comparison contract |
| [TIME-02](epics/050-shared-date-range-semantics/tasks/TIME-02.md) | 050-shared-date-range-semantics | done | TIME-01 | time_contract_tests | Pin shared date bounds and comparison mapping with failing unit/API tests |
| [TIME-03](epics/050-shared-date-range-semantics/tasks/TIME-03.md) | 050-shared-date-range-semantics | done | TIME-02 | time03_implementation | Implement shared date engine, typed selector and comparison adapter |
| [TIME-04](epics/050-shared-date-range-semantics/tasks/TIME-04.md) | 050-shared-date-range-semantics | done | TIME-01, TIME-02 | time04_tests | Pin cross-screen period-selection and monetary-parity behavior with failing integration tests |
| [TIME-05](epics/050-shared-date-range-semantics/tasks/TIME-05.md) | 050-shared-date-range-semantics | todo | TIME-03, TIME-04 |  | Integrate unified range selection across all applicable views |
| [TIME-06](epics/050-shared-date-range-semantics/tasks/TIME-06.md) | 050-shared-date-range-semantics | todo | TIME-05 |  | Independently verify date-selection consistency and source evidence |
| [INV-00](epics/060-investment-visibility/tasks/INV-00.md) | 060-investment-visibility | done |  | codex | Isolate spending before existing-item investment consent |
| [INV-01](epics/060-investment-visibility/tasks/INV-01.md) | 060-investment-visibility | in-progress |  | codex | Validate Schwab and Fidelity investment coverage |
| [INV-02](epics/060-investment-visibility/tasks/INV-02.md) | 060-investment-visibility | done | INV-00 | codex | Freeze investment domain and accounting boundaries |
| [INV-03](epics/060-investment-visibility/tasks/INV-03.md) | 060-investment-visibility | done | INV-02 | codex | Pin ingestion and spending-isolation regression contracts |
| [INV-04](epics/060-investment-visibility/tasks/INV-04.md) | 060-investment-visibility | done | INV-03 | codex | Implement isolated investment ingestion and valuation history |
| [INV-05](epics/060-investment-visibility/tasks/INV-05.md) | 060-investment-visibility | done | INV-04 |  | Independently verify ingestion and spending isolation |
| [INV-06](epics/060-investment-visibility/tasks/INV-06.md) | 060-investment-visibility | done | INV-05, TIME-01 | gpt-5.6-luna | Design Investments visibility and Overview navigation proposal |
| [INV-07](epics/060-investment-visibility/tasks/INV-07.md) | 060-investment-visibility | done | INV-06 | gpt-5.6-luna | Pin balances and navigation interaction contracts |
| [INV-08](epics/060-investment-visibility/tasks/INV-08.md) | 060-investment-visibility | in-progress | INV-07, TIME-03 | gpt-5.6-luna | Build the Investments balances and holdings experience |
| [INV-09](epics/060-investment-visibility/tasks/INV-09.md) | 060-investment-visibility | in-progress | INV-08 | independent-verifier | Independently verify the initial visibility milestone |
| [INV-10](epics/060-investment-visibility/tasks/INV-10.md) | 060-investment-visibility | todo | INV-09 |  | Freeze contribution and investment-gain contracts with failing tests |
| [INV-11](epics/060-investment-visibility/tasks/INV-11.md) | 060-investment-visibility | todo | INV-10 |  | Implement reconciled flows and contribution-versus-growth charts |
| [INV-12](epics/060-investment-visibility/tasks/INV-12.md) | 060-investment-visibility | todo | INV-11 |  | Independently verify flows and dollar performance |
| [INV-13](epics/060-investment-visibility/tasks/INV-13.md) | 060-investment-visibility | todo | INV-09 |  | Pin pooled exposure and editable classification contracts |
| [INV-14](epics/060-investment-visibility/tasks/INV-14.md) | 060-investment-visibility | todo | INV-13 |  | Implement editable pooled allocation |
| [INV-15](epics/060-investment-visibility/tasks/INV-15.md) | 060-investment-visibility | todo | INV-14 |  | Independently verify pooled allocation |
| [INV-16](epics/060-investment-visibility/tasks/INV-16.md) | 060-investment-visibility | todo | INV-12 |  | Freeze return methodology and numerical oracles |
| [INV-17](epics/060-investment-visibility/tasks/INV-17.md) | 060-investment-visibility | todo | INV-16 |  | Implement qualified money-weighted and time-weighted returns |
| [INV-18](epics/060-investment-visibility/tasks/INV-18.md) | 060-investment-visibility | todo | INV-17 |  | Independently verify returns and performance presentation |
| [INV-19](epics/060-investment-visibility/tasks/INV-19.md) | 060-investment-visibility | todo | INV-15, INV-18 |  | Prepare integrated investment visibility handoff |
| [SI-01](epics/070-spending-integrity/tasks/SI-01.md) | 070-spending-integrity | in-progress |  | Codex | Freeze changed accounting expectations and reuse existing tests |
| [SI-02](epics/070-spending-integrity/tasks/SI-02.md) | 070-spending-integrity | todo | SI-01 |  | Protect existing decisions, precise scopes and replay behavior |
| [SI-03](epics/070-spending-integrity/tasks/SI-03.md) | 070-spending-integrity | todo | SI-02 |  | Extend existing transaction boundaries through validation |
| [SI-04](epics/070-spending-integrity/tasks/SI-04.md) | 070-spending-integrity | todo | SI-03 |  | Recompute transfer candidates without self-training or stale winners |
| [SI-05](epics/070-spending-integrity/tasks/SI-05.md) | 070-spending-integrity | todo | SI-04 |  | Calculate economic treatment once and expose unresolved amounts |
| [SI-06](epics/070-spending-integrity/tasks/SI-06.md) | 070-spending-integrity | todo | SI-05 |  | Build Data Health and connect existing review actions |
| [SI-07](epics/070-spending-integrity/tasks/SI-07.md) | 070-spending-integrity | todo | SI-05 |  | Run Plaid-only checks and show coverage and freshness |
| [SI-08](epics/070-spending-integrity/tasks/SI-08.md) | 070-spending-integrity | todo | SI-06, SI-07 |  | Independently verify the complete workflow and rehearse rollback |
| [SI-09](epics/070-spending-integrity/tasks/SI-09.md) | 070-spending-integrity | todo | SI-08 |  | Optional feasibility study for Plaid Liabilities |
