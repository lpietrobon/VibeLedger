# Daily spending spikes on main

Retrospective inventory of c06270f, 2026-12-29. [PR #26](https://github.com/lpietrobon/VibeLedger/pull/26) incorporated the earlier spending work. See the [accuracy audit](../../../spending-accuracy-audit-2026-10-25.md).

## Current calculation

- [Timeline API](../../../../../app/api/routes.py) uses inclusive posted dates, account IDs and signed expenses. It excludes pending entries, confirmed transfers and suppressed duplicates. Refunds reduce the daily sum. The timeline accepts up to 3,661 dates plus a 35-day lookback.
- [Detector](../../../../../app/services/timeline_spikes.py) compares each day's net expense with the median of the preceding 28 calendar days, including empty days as zeros. It abstains without 14 positive days and a first record at least 21 days earlier. This cannot certify complete or current history.
- A same-merchant charge 27–34 days earlier within the larger of $1 or 10% of the current charge can count as monthly if the merchant did not appear during the preceding 21 days. Such charges increase the baseline and leave the driver ranking.
- Positive daily spend qualifies when excess over the adjusted baseline reaches both $100 and 1.5 times the absolute historical median and a nonrecurring charge exists. The largest eligible charge wins, with the lower transaction ID breaking ties. Its potential contribution is capped at excess. No other attribution is implied.
- Example with no monthly charges and a $200 median. A day with $850, $350 and no refunds totals $1,200. Excess is $1,000. The $850 charge could explain at most 85%, leaving $150 unexplained. A $200 refund lowers excess to $800 and caps the share at 100%.

## Interaction and limitations

[Spending](../../../../../frontend/src/routes/spending.tsx) can select the first detected date by default. The point represents that day's increment. The day endpoint defaults to five entries. The Transactions link carries the same start and end date, timeline source and posted-spend filter. Account selection relies on application state. The link alone does not reconstruct the original account selection or comparison.

[The cumulative chart](../../../../../frontend/src/components/finance/charts/CumulativeChart.tsx) accepts the spikes prop but does not render those markers. [Marker removal](https://github.com/lpietrobon/VibeLedger/commit/db1c175) was intentional. Day percentages use net daily spend, a different denominator from excess. Reconcile all signed entries to observed spend before accepting the drilldown.

## Checks run on c06270f

On 2026-12-29 the following targeted backend run passed 18 tests with two warnings. The frontend suite passed all 99 tests. These checks establish current behavior only.

```sh
python -m pytest -q tests/test_spk02_timeline_spikes_tdd.py tests/test_spike_interpretation_invariants.py tests/test_time_spending_windows.py tests/test_spending_accuracy_invariants.py
(cd frontend && TZ=America/Los_Angeles npm test)
```
