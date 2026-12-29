# SI-01 · Repository inventory

Source [main c06270f](https://github.com/lpietrobon/VibeLedger/tree/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6). All 322 files were retrieved and checked against the Git tree. The signal column is a mechanical text search across 318 files. It is a discovery aid, not an assertion that a file implements a feature. PNGs were checked by identity only. See [the plan](SI-01-plan.md) for verified execution paths and duplicates.

## Backend · 32

Follow imports, writes and accounting consumers. See plan §4 for affected owners.

| Path | Blob prefix | Signals |
|---|---|---|
| `app/__init__.py` | e69de29bb2 | — |
| `app/api/__init__.py` | e69de29bb2 | — |
| `app/api/routes.py` | a47cd48b24 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `app/core/__init__.py` | e69de29bb2 | — |
| `app/core/auth.py` | f316d764d4 | Quality |
| `app/core/config.py` | 3f0217b63b | Acquisition |
| `app/core/time.py` | 9394563df5 | — |
| `app/db/__init__.py` | e69de29bb2 | — |
| `app/db/base.py` | fa2b68a5d2 | — |
| `app/db/schema_patches.py` | b0fa2099a7 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality |
| `app/db/session.py` | 40615e1947 | — |
| `app/main.py` | cdec508d07 | — |
| `app/models/__init__.py` | e69de29bb2 | — |
| `app/models/models.py` | 79f58e6830 | Acquisition, Transfers, Corrections, Review, Scope |
| `app/schemas/__init__.py` | e69de29bb2 | — |
| `app/schemas/plaid.py` | 356bad078b | Transfers, Corrections, Review, Scope |
| `app/services/__init__.py` | e69de29bb2 | — |
| `app/services/accounting.py` | 115292a62d | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality |
| `app/services/category_catalog.py` | d18033e9af | Acquisition, Corrections, Reports, Quality |
| `app/services/category_resolver.py` | 0cdc185b76 | Acquisition, Reports, Scope, Quality |
| `app/services/connect_service.py` | ae0708c425 | Writes |
| `app/services/duplicate_corrections.py` | 8ec75a704b | Acquisition, Transfers, Corrections, Review, Scope, Writes |
| `app/services/plaid_client.py` | 6a93800c17 | Acquisition, Scope |
| `app/services/recurring_detector.py` | bed0e9d17b | Acquisition, Transfers, Corrections, Reports, Scope |
| `app/services/refund_detector.py` | 4a199e2b52 | Acquisition, Transfers, Corrections, Reports, Scope, Writes |
| `app/services/scheduler.py` | 69dc258287 | Acquisition |
| `app/services/search_query.py` | 328513c079 | Transfers, Corrections, Reports, Review, Scope |
| `app/services/security.py` | ca569d73b6 | — |
| `app/services/sync_service.py` | 31dc686e78 | Acquisition, Transfers, Corrections, Review, Scope, Quality, Writes |
| `app/services/timeline_spikes.py` | 121378f299 | Transfers, Corrections, Reports, Quality |
| `app/services/transfer_detector.py` | 7a1ae12a7e | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `app/services/txn_fingerprint.py` | c25a8abd82 | Corrections |

## Client · 53

Follow scope, navigation, state and user actions. Keep presentation-only files unchanged.

| Path | Blob prefix | Signals |
|---|---|---|
| `frontend/.gitignore` | 3ddc45800d | — |
| `frontend/README.md` | 718890d945 | Acquisition, Transfers, Reports |
| `frontend/index.html` | f944986258 | Reports |
| `frontend/package.json` | 403933012a | — |
| `frontend/preview-server.mjs` | 42229ddc4d | Quality |
| `frontend/public/favicon.svg` | 277b060a8d | — |
| `frontend/src/App.tsx` | c978467cf7 | Transfers, Reports |
| `frontend/src/components/finance/AnnotationSheet.tsx` | 96e5ad180b | Acquisition, Transfers, Corrections, Reports, Review |
| `frontend/src/components/finance/CategoryComparison.tsx` | 076a8d13e6 | — |
| `frontend/src/components/finance/CategoryPicker.tsx` | 08f42c6d10 | Acquisition, Quality |
| `frontend/src/components/finance/DateRangeSelector.tsx` | 9f9fe60f0e | Scope |
| `frontend/src/components/finance/Delta.tsx` | 178d1563cc | Reports |
| `frontend/src/components/finance/KpiCard.tsx` | 411da1f5b8 | Reports |
| `frontend/src/components/finance/PriorPeriodsControl.tsx` | 4fd648467e | — |
| `frontend/src/components/finance/SearchBar.tsx` | 7675434055 | Scope |
| `frontend/src/components/finance/Section.tsx` | 98f0b4230a | — |
| `frontend/src/components/finance/TransactionRow.tsx` | 121bef9c46 | Transfers, Corrections, Reports, Review |
| `frontend/src/components/finance/charts/CalendarHeatmap.tsx` | 4f8fc29040 | Reports |
| `frontend/src/components/finance/charts/CashflowChart.tsx` | 98e2519bb2 | Reports |
| `frontend/src/components/finance/charts/CategoryBarChart.tsx` | 00c2f41bee | Corrections |
| `frontend/src/components/finance/charts/CumulativeChart.tsx` | 9f88746e3f | Reports |
| `frontend/src/components/finance/charts/MoversChart.tsx` | ee75d9d062 | — |
| `frontend/src/components/finance/charts/SankeyChart.tsx` | f07de07469 | Corrections, Reports, Quality |
| `frontend/src/components/finance/charts/SpendingTimelineChart.tsx` | 1d6b6c7987 | Reports |
| `frontend/src/components/finance/charts/TransactionTimeline.tsx` | 28e6302521 | — |
| `frontend/src/components/layout/AppShell.tsx` | b415944338 | Reports, Scope, Writes |
| `frontend/src/components/layout/Sheet.tsx` | 357e3cef84 | — |
| `frontend/src/lib/accountScope.ts` | aa841b852b | Scope |
| `frontend/src/lib/api/cache.ts` | 5959992549 | Writes |
| `frontend/src/lib/api/client.ts` | 85ace0b0b5 | Transfers, Corrections, Reports, Review, Scope, Quality |
| `frontend/src/lib/api/theme.ts` | e28595f418 | Reports, Quality |
| `frontend/src/lib/api/types.ts` | f5cbf96385 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality |
| `frontend/src/lib/categoryDrilldown.ts` | a5802e3c10 | Reports |
| `frontend/src/lib/dateRange.ts` | 41c2825a67 | Scope |
| `frontend/src/lib/format.ts` | 65da6f5f47 | — |
| `frontend/src/lib/transactionCsv.ts` | dfc931e79f | Review, Scope |
| `frontend/src/lib/usePriorPeriodCount.ts` | 476a10693f | — |
| `frontend/src/main.tsx` | 3b44fb409b | — |
| `frontend/src/routes/accounts.tsx` | 2433860d78 | Corrections, Reports, Scope, Quality |
| `frontend/src/routes/add-account.tsx` | 09b0f45e47 | Acquisition, Reports, Writes |
| `frontend/src/routes/index.tsx` | 22541fa775 | Transfers, Corrections, Reports, Review, Scope, Quality |
| `frontend/src/routes/insights.tsx` | 4deca2583d | Reports, Scope |
| `frontend/src/routes/more.tsx` | 32f39b8024 | Acquisition, Transfers |
| `frontend/src/routes/recurring.tsx` | 1f79aae618 | Reports, Review, Quality, Writes |
| `frontend/src/routes/rules.tsx` | 1a3f03aedb | Reports, Writes |
| `frontend/src/routes/spending.tsx` | e9b284a067 | Corrections, Reports, Scope, Writes |
| `frontend/src/routes/transactions.tsx` | 11ab01bc31 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Writes |
| `frontend/src/routes/transfers.tsx` | 47f622d7f3 | Transfers, Reports, Review, Scope, Writes |
| `frontend/src/styles.css` | a9806b4229 | — |
| `frontend/src/vite-env.d.ts` | 11f02fe2a0 | — |
| `frontend/tsconfig.json` | 64cdb85cbb | — |
| `frontend/vite.config.ts` | a00527a9a3 | Reports |
| `frontend/vitest.config.ts` | f03f526837 | — |

## Tests · 68

Existing behavior evidence. Extend focused suites. Preserve unrelated expectations.

| Path | Blob prefix | Signals |
|---|---|---|
| `frontend/src/components/finance/AnnotationSheet.test.ts` | 0ada141ed1 | Acquisition |
| `frontend/src/components/finance/CategoryPicker.test.ts` | 4432374dc0 | Transfers |
| `frontend/src/components/finance/SearchBar.test.ts` | b4925f3a38 | Review |
| `frontend/src/components/finance/charts/SankeyChart-composition-tdd.test.tsx` | b4a4526c5f | Corrections, Reports |
| `frontend/src/components/finance/charts/SankeyChart-readability-tdd.test.tsx` | 463a3d6bec | Corrections, Reports, Quality |
| `frontend/src/components/finance/charts/SankeyChart.test.tsx` | 2d78ab5dcf | Corrections, Reports |
| `frontend/src/components/finance/charts/TransactionTimeline.test.ts` | 47a67af3cc | — |
| `frontend/src/components/finance/date-controls-ux.test.tsx` | 0a850c56b8 | Scope |
| `frontend/src/lib/api/category-drilldown-tdd.test.ts` | 915bc28020 | Reports |
| `frontend/src/lib/api/client.test.ts` | 985a0112e7 | Transfers, Corrections, Reports, Review, Scope, Quality |
| `frontend/src/lib/api/duplicate-correction-tdd.test.ts` | 2c4642607a | Corrections |
| `frontend/src/lib/categoryDrilldown-contract.test.ts` | 128b795a4a | Reports |
| `frontend/src/lib/dateRange.test.ts` | 71060c84a4 | Reports, Scope |
| `frontend/src/lib/format-date-tdd.test.ts` | 4a92580270 | — |
| `frontend/src/routes/cashflow-ux-walkthrough.test.tsx` | ace622cc38 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `frontend/src/routes/category-drilldown-tdd.test.tsx` | d06b7580d4 | Acquisition, Transfers, Corrections, Reports, Review, Quality, Writes |
| `frontend/src/routes/duplicate-correction-tdd.test.tsx` | 35b95aa340 | Acquisition, Transfers, Corrections, Reports, Review, Writes |
| `frontend/src/routes/duplicate-correction-verifier.test.tsx` | a5a9e7ea9d | Acquisition, Transfers, Corrections, Review, Writes |
| `frontend/src/routes/spending-selected-day-ux.test.tsx` | 3f1c2a6cf0 | Reports, Scope, Writes |
| `tests/cashflow_fixture.py` | e6dd0312a4 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Writes |
| `tests/category_drilldown_fixture.py` | c74e9f46ff | Acquisition, Transfers, Corrections, Scope, Quality, Writes |
| `tests/conftest.py` | 9dce9837b0 | Acquisition |
| `tests/duplicate_correction_fixture.py` | 846a7c1b11 | Acquisition, Corrections, Reports, Scope, Writes |
| `tests/test_analytics_contracts.py` | 3c909bfc2f | Acquisition, Transfers, Corrections, Reports, Scope, Quality, Writes |
| `tests/test_auth.py` | 5a264d95cb | Quality |
| `tests/test_cashflow_reporting.py` | 1002f17d26 | Acquisition, Corrections, Reports, Review, Scope, Quality, Writes |
| `tests/test_categories_api.py` | ff1c4a4415 | Acquisition, Transfers, Scope, Writes |
| `tests/test_category_resolver.py` | c76fef683c | Acquisition, Scope |
| `tests/test_category_rules_api.py` | 59af02d6e2 | Acquisition, Reports, Scope, Writes |
| `tests/test_cf10_independent_verifier.py` | 0a5c78950e | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `tests/test_connect_flow.py` | 35c54dec91 | — |
| `tests/test_connect_service.py` | 6218fcbd10 | Writes |
| `tests/test_deploy_doctor.py` | d027f6e91f | — |
| `tests/test_health.py` | 1148207758 | Quality |
| `tests/test_insights_analytics.py` | 49968df271 | Acquisition, Transfers, Corrections, Reports, Scope, Writes |
| `tests/test_mobile_analytics.py` | 7540db2605 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Writes |
| `tests/test_mobile_period_controls.py` | 5b31d9121d | Acquisition, Corrections, Reports, Review, Scope, Writes |
| `tests/test_needs_attention_drilldown.py` | 0ede76e823 | Acquisition, Transfers, Corrections, Review, Scope, Quality, Writes |
| `tests/test_pi07_card_payment_detection.py` | 0568379f02 | Acquisition, Transfers, Review, Scope, Writes |
| `tests/test_pi13_category_drilldown_tdd.py` | c51868c5a2 | Transfers, Corrections, Reports |
| `tests/test_pi15_duplicate_tdd.py` | 71972d1492 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Writes |
| `tests/test_pi16_duplicate_verifier.py` | 513cc41227 | Acquisition, Transfers, Corrections, Scope, Writes |
| `tests/test_pi19_card_payment_tdd.py` | 0920557a41 | Acquisition, Transfers, Reports, Review, Scope, Quality, Writes |
| `tests/test_pi20_card_payment_verifier.py` | 6cb419a390 | Acquisition, Transfers, Reports, Review, Scope, Writes |
| `tests/test_pi27_generic_transfer_reconciliation_tdd.py` | 868bed438e | Acquisition, Transfers, Reports, Review, Scope, Quality, Writes |
| `tests/test_pi28_generic_transfer_implementation.py` | ec71a38514 | Acquisition, Transfers, Review, Scope, Quality, Writes |
| `tests/test_pi30_variable_description_route_tdd.py` | 360a90203f | Acquisition, Transfers, Reports, Review, Scope, Quality, Writes |
| `tests/test_pi31_one_sided_card_repayment.py` | 2be88793b3 | Acquisition, Transfers, Reports, Review, Scope, Quality, Writes |
| `tests/test_plaid_client.py` | be2f9cce7e | Acquisition, Reports, Review, Scope |
| `tests/test_recurring_api.py` | 8dceb5f1ef | Acquisition, Transfers, Scope, Writes |
| `tests/test_recurring_detector.py` | b09854d7e2 | Reports, Scope, Quality |
| `tests/test_refund_detector.py` | 2c7b394164 | Acquisition, Corrections, Reports, Scope, Writes |
| `tests/test_reporting_response_contract.py` | b7bd0a7d40 | Corrections, Reports, Quality |
| `tests/test_sankey_refund_credits.py` | f5feaacba4 | Corrections, Reports, Writes |
| `tests/test_scheduler.py` | a763924371 | Acquisition, Writes |
| `tests/test_search_query.py` | d93bf0e0ce | Corrections, Review, Scope |
| `tests/test_security.py` | 3061dbd5c3 | — |
| `tests/test_spending_accuracy_invariants.py` | 7935aaa2ff | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `tests/test_spike_interpretation_invariants.py` | 21306f52d6 | Corrections, Reports |
| `tests/test_spk02_timeline_spikes_tdd.py` | e9699232f8 | Corrections, Reports |
| `tests/test_sync_and_annotations.py` | 892dc5f09d | Acquisition, Transfers, Corrections, Review, Scope, Writes |
| `tests/test_sync_atomicity.py` | 09f3322c91 | Acquisition, Scope, Writes |
| `tests/test_sync_service.py` | 7be8664c65 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `tests/test_time_spending_windows.py` | 6d88f0caeb | Acquisition, Reports, Review, Scope, Writes |
| `tests/test_transaction_routes.py` | 2b1071f7b2 | Acquisition, Corrections, Review, Scope, Writes |
| `tests/test_transaction_search_api.py` | 68befdc05e | Acquisition, Corrections, Review, Scope, Writes |
| `tests/test_transfer_detector.py` | a4afd798d6 | Acquisition, Transfers, Reports, Scope, Writes |
| `tests/test_transfers_api.py` | d22afbcfe5 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |

## Standalone reports · 3

Diagnostic only. Resolve raw movement versus spending labels.

| Path | Blob prefix | Signals |
|---|---|---|
| `analytics/account_timeline_60d.py` | 1ae80ed886 | Reports, Scope |
| `analytics/balance_by_type_lines.py` | 2dd523fcbd | Reports, Scope |
| `analytics/category_charts.py` | 512062b8f6 | Acquisition, Reports |

## Roadmap · 82

Check existing scope and dependencies. Preserve generated indexes and task history.

| Path | Blob prefix | Signals |
|---|---|---|
| `docs/roadmap/README.md` | 95ba6e495e | Reports, Review, Quality |
| `docs/roadmap/_archive/epics/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/_archive/tasks/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/_blocked.md` | ae9b2b6ceb | — |
| `docs/roadmap/_registry.md` | a93e0cd5ee | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/_epic.md` | e39217abb3 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/spirit.md` | 3979adcc10 | Reports, Review |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-01.md` | 3a3725f362 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-02.md` | 89ec72599c | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-03.md` | c66e62fe75 | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-04.md` | dedd6c745c | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-05.md` | cc409f7122 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-06.md` | ca3132e56d | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-07.md` | 9adcb2157a | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-08.md` | c1b6ff33d8 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-09.md` | 6f7d3eedc8 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-10.md` | a32a0dd66e | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-11.md` | 59092cdc60 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-12.md` | bcd742889c | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-13.md` | 1ebdbafbb3 | Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/tasks/CF-14.md` | 9dc6c812c5 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/_epic.md` | b1ef283843 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/spirit.md` | 96bb870744 | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-01.md` | e42c386bb4 | Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-02.md` | 2b3731ff1a | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-03.md` | 8663912e5f | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-04.md` | 07741da767 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-05.md` | 564282dcb3 | Corrections, Review, Quality, Writes |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-06.md` | 61cc357f14 | Acquisition, Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-07.md` | 0920f09ae0 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-08.md` | 5428744b07 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-09.md` | ce38c1ed09 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-10.md` | 885bc0eb3b | Corrections, Reports, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-11.md` | 66fef63afc | Transfers, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-12.md` | 2a64eecf1b | Transfers, Corrections, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-13.md` | 4b252332e2 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-14.md` | cdf972a9d8 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-15.md` | 9b922b0bda | Transfers, Corrections, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-16.md` | 80d880784d | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-17.md` | 9900e9838b | Corrections, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-18.md` | 9e25e01652 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-19.md` | ae975a5b6a | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-20.md` | 1a4e0482eb | Transfers, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-21.md` | 4205a3ec1d | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-22.md` | 8bc700faaf | Corrections, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-23.md` | e6cb3d1247 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-24.md` | f05a275cc0 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-25.md` | b3bb294624 | Transfers, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-26.md` | a4bd0f30f7 | Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-27.md` | bdbde6dbc7 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-28.md` | ca42e0d18f | Transfers, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-29.md` | 79e730416f | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/tasks/PI-30.md` | 3c10217681 | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/030-inspectable-aggregates/_epic.md` | 8769a7ffe9 | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/030-inspectable-aggregates/spirit.md` | 9654cffc10 | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/030-inspectable-aggregates/tasks/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/epics/030-inspectable-aggregates/tasks/INSP-01.md` | 80a136c71b | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/030-inspectable-aggregates/tasks/INSP-02.md` | 3d786183e7 | Transfers, Corrections, Reports |
| `docs/roadmap/epics/030-inspectable-aggregates/tasks/INSP-03.md` | 740b7be5bb | Transfers, Corrections, Reports |
| `docs/roadmap/epics/030-inspectable-aggregates/tasks/INSP-04.md` | 4dc11a72f1 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/040-timeline-spike-attribution/_epic.md` | 91a01e540c | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/040-timeline-spike-attribution/spirit.md` | 53e7538863 | Reports |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-01.md` | b77a168925 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-02.md` | 1b97ce71bf | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-03.md` | b5866b41aa | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-04.md` | 41c62a1273 | Corrections, Reports, Review |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-05.md` | 08ad88c552 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/040-timeline-spike-attribution/tasks/SPK-06.md` | bfdf7d66b7 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/050-shared-date-range-semantics/_epic.md` | 7491322276 | Transfers, Reports, Review |
| `docs/roadmap/epics/050-shared-date-range-semantics/spirit.md` | 07f5379b01 | Reports |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-01.md` | 555445cf7e | Corrections, Reports, Scope, Quality |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-02.md` | 0a66dcfaf5 | Reports, Review, Quality |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-03.md` | c055d3df8d | Reports, Scope |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-04.md` | fb20b3851c | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-05.md` | 5b9b515be8 | Reports |
| `docs/roadmap/epics/050-shared-date-range-semantics/tasks/TIME-06.md` | 16ff9eb888 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/requirements.txt` | 5e1d2e791d | — |
| `docs/roadmap/scan.py` | 77a22acff0 | Corrections |
| `docs/roadmap/spending-accuracy-audit-2026-10-25.md` | ee32fdb48d | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/spending-ux-priorities-2026-10-25.md` | 326c64e03a | Transfers, Corrections, Reports, Review, Quality |

## Roadmap evidence · 59

Historical evidence, never treated as live implementation.

| Path | Blob prefix | Signals |
|---|---|---|
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-accounting-probe.py` | 1554e16d27 | Acquisition, Transfers, Corrections, Reports, Scope, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-audit.md` | 765f9aad04 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-baseline-frontend-tests.txt` | 4497b373e2 | — |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-baseline-probe.json` | e1d5ed1bcf | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-draft-manifest.json` | 2611f07543 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-recovered-progress.md` | faca8b5815 | Acquisition, Transfers, Corrections, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-01-unpublished-draft.patch` | 40c4e9968f | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-02-accounting-contract.md` | e69bb4fd7f | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-02-ledger-fixture.json` | 20f434f1df | Transfers, Corrections, Reports |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-02-recovered-accounting-example.md` | 10b022b1a2 | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-02-review.md` | f525fef542 | Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-03-ux-review.md` | 0de4b44373 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-baseline-backend-tests.txt` | d6cb891683 | Acquisition, Transfers, Corrections, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-coverage-summary.json` | 6f92cbeeab | Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-draft-backend-tests.txt` | 2d45d0a5aa | Acquisition, Transfers, Corrections, Review, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-draft-frontend-checks.txt` | 7e899af7ab | Transfers, Reports |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-foundation-backend-tests.txt` | 9649fc38c5 | Acquisition, Transfers, Corrections, Review, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-foundation-coverage.json` | 5b425f3222 | Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-foundation-frontend-checks.txt` | 5e9ea24ed2 | Transfers, Reports |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-04-resume-plan.md` | 3d7acd8a22 | Acquisition, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-05-atomicity-after.txt` | 45c23bea55 | Acquisition, Transfers, Corrections, Review, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-05-atomicity-before.txt` | 5ef6eb041f | Acquisition, Scope, Quality, Writes |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-05-atomicity-coverage.json` | 6c1f76a394 | Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-09-review-capability-inventory.md` | 5452aa1e88 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-10-independent-verification.md` | 10d8e7ef0d | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-11-browser-verification-blocked.md` | 52ea939f9f | Transfers, Reports, Review |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-12-final-checks.md` | 689905222f | Corrections, Reports, Quality |
| `docs/roadmap/epics/010-trustworthy-cashflow/artifacts/CF-13-handoff-draft.md` | 4aa6057823 | Transfers, Corrections, Reports, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-01-streamlit-retirement.md` | 5a41013758 | Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-02-category-drilldown-implementation.md` | ebb09c2eeb | Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-03-duplicate-contract.md` | ca44ae8d40 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-04-duplicate-implementation.md` | 5f3349f819 | Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-05-duplicate-ui-walkthrough.md` | 662765b07a | Corrections, Reports, Review, Scope |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-06-card-payment-sankey-audit.md` | 0f19fa3660 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-07-card-payment-sankey-correction.md` | 78a5984b30 | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-08-sankey-readability.md` | 9178b25b8b | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-09-sankey-composition.md` | 28f67d99f1 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-10-sankey-composition.md` | c2196326b4 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-13-category-drilldown-fixture.json` | f0293c619d | Transfers, Corrections, Reports |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-13-category-drilldown-tdd.md` | 22848db2d1 | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-14-category-drilldown-verification.md` | 322bce4059 | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-15-duplicate-tdd.md` | 99d12b067a | Acquisition, Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-16-duplicate-verification.md` | 3210e3de45 | Transfers, Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-17-duplicate-ui-tdd.md` | cac76181aa | Corrections, Reports, Scope, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-18-duplicate-ui-verification.md` | 103e840e96 | Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-19-card-payment-sankey-tdd.md` | 45ea22c275 | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-20-card-payment-sankey-verification.md` | 2f8be9670a | Transfers, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-21-sankey-readability-tdd.md` | b67c269a55 | Corrections, Reports, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-22-sankey-readability-verification.md` | 207ca6892b | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-23-sankey-composition-tdd.md` | d3078c297d | Transfers, Corrections, Reports, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-24-sankey-composition-verification.md` | 9b2c5273e6 | Corrections, Reports, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-25-date-formatting-tdd.md` | 5efeb24722 | Transfers, Review |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-26-date-formatting-verification.md` | 4515bc31f8 | Transfers |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-27-generic-transfer-reconciliation-tdd.md` | a56848082c | Transfers, Corrections, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-29-generic-transfer-reconciliation-verification.md` | c69d3a89e8 | Transfers, Review, Quality |
| `docs/roadmap/epics/020-product-integrity/artifacts/PI-30-variable-description-route-tdd.md` | 8e949e5020 | Transfers, Review, Quality |
| `docs/roadmap/epics/030-inspectable-aggregates/artifacts/.gitkeep` | e69de29bb2 | — |
| `docs/roadmap/epics/030-inspectable-aggregates/artifacts/INSP-01-category-drilldown-contract.md` | 3d18bab47c | Transfers, Corrections, Reports, Review |

## Support · 20

Support, operations or documentation. Reuse current CI and deployment workflow.

| Path | Blob prefix | Signals |
|---|---|---|
| `.env.example` | 843a3a019d | Acquisition |
| `.github/workflows/tests.yml` | 644f4918c8 | Quality |
| `.gitignore` | 2842de2508 | Quality |
| `.streamlit/config.toml` | 7c595d0a09 | — |
| `CLAUDE.md` | 8f8d288171 | Acquisition, Transfers, Corrections, Reports, Review, Scope, Quality |
| `LICENSE` | 454b9aae4b | — |
| `README.md` | 722c9de13e | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `deploy/systemd/vibeledger-frontend.service.in` | 2e0ab7424f | — |
| `deploy/systemd/vibeledger.service.in` | 301006a9ed | — |
| `dev_plan.md` | 9b968dddef | — |
| `docs/Roadmap-as-Files Pattern` | 6fcd0e08e9 | — |
| `docs/deployment.md` | 0afdbad0b8 | Acquisition, Quality |
| `docs/finance-intelligence-roadmap.md` | 3d1f17c80d | Acquisition, Corrections, Reports, Review, Quality |
| `docs/testing.md` | 4e15e6a825 | Acquisition, Transfers, Corrections, Reports, Review, Quality |
| `docs/transaction-search-spec.md` | 7fb481eeb2 | Transfers, Corrections, Review, Scope |
| `pyproject.toml` | c45b4466e4 | Acquisition, Quality |
| `scripts/backup_db.sh` | 3f7dbd3fc0 | — |
| `scripts/connect_funnel.sh` | 9a900fec86 | Acquisition |
| `scripts/deploy.sh` | f06640d3e2 | — |
| `scripts/deploy_doctor.py` | 5013b123ff | Quality |

## Dependency lock · 1

Keep dependency management unchanged.

| Path | Blob prefix | Signals |
|---|---|---|
| `frontend/package-lock.json` | bd68b43efd | Corrections, Quality |

## Binary asset · 4

No accounting behavior.

| Path | Blob prefix | Signals |
|---|---|---|
| `frontend/public/apple-touch-icon-180x180.png` | a07a91067a | — |
| `frontend/public/maskable-512x512.png` | e79e20e109 | — |
| `frontend/public/pwa-192x192.png` | eef4ea62dc | — |
| `frontend/public/pwa-512x512.png` | e4e2dcb0b4 | — |
