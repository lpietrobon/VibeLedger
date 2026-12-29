# Shared dates on main

Retrospective inventory of c06270f, 2026-12-29. [Date helpers](../../../../../frontend/src/lib/dateRange.ts) own inclusive day bounds. The [client](../../../../../frontend/src/lib/api/client.ts) serializes the requests and [analytics routes](../../../../../app/api/routes.py) compute money.

## Recorded behavior

The browser uses local today and calendar arithmetic on date-only values. [Unit tests](../../../../../frontend/src/lib/dateRange.test.ts) fix today at 2026-10-25. The following ranges all include October 25.

| Preset | First included day |
| --- | --- |
| Current month | 2026-10-01 |
| Current year | 2026-01-01 |
| Last 30 days | 2026-09-26 |
| Last 365 days | 2025-10-26 |

October 5–15 maps to September 5–15 under previous month and September 24–October 4 under preceding equal period. Calendar shifts clip endpoints independently, so March 29–31, 2026 maps to February 28 alone. February 29 clips to February 28 in a non-leap year. Unequal periods require disclosure. The helpers reject reversed or invalid dates and allow an explicitly unbounded pair for All. The basic range validator does not enforce a future-date cutoff.

## Remaining decisions and tests

- [Selector](../../../../../frontend/src/components/finance/DateRangeSelector.tsx) is shared by Overview, Spending, Insights and Transactions. Transactions retains All and explicit startDate/endDate query bounds. Verify bookmarks, back navigation, refresh and account scope before accepting parity.
- Helpers model none, previous month, previous year and preceding equal period. Presets pick defaults. Applying custom dates selects the preceding equal period. Independent comparison choice remains open.
- Spending pace can display full prior months or years while KPIs use elapsed dates. Verify each displayed comparison against its own requested interval. Test absent history, DST boundaries, invalid and future ranges, and long-window limits on every applicable endpoint. Missing history remains unverified.

## Checks run on c06270f

On 2026-12-29 the following targeted backend run passed 18 tests with two warnings. The frontend suite passed all 99 tests. These checks establish current behavior only.

```sh
python -m pytest -q tests/test_spk02_timeline_spikes_tdd.py tests/test_spike_interpretation_invariants.py tests/test_time_spending_windows.py tests/test_spending_accuracy_invariants.py
(cd frontend && TZ=America/Los_Angeles npm test)
```
