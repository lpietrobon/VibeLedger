# Investment flow arithmetic draft

This draft covers the arithmetic after source evidence and period coverage have been validated. It does not establish that Plaid supplies a complete activity history or that a given event is an external flow.

- Amounts are nonnegative USD values. An inflow contributes to gross deposits and an outflow to gross withdrawals.
- For a selected account set, a verified pair whose two accounts are selected is internal. When only one account is selected, its leg is an external flow for that account.
- A transfer pair requires two distinct accounts, opposite directions and equal supported values. A missing, conflicting, unvalued, cross-currency or duplicate leg cannot be assumed to cancel.
- Opening capital plus gross deposits minus gross withdrawals is the capital baseline. Ending observed value minus that baseline is total gain, including income and fees, not pure price appreciation.
- Opening 1,000, deposit 200 and closing 1,250 yields baseline 1,200 and gain 50. Opening 1,000, withdrawal 100 and closing 950 yields baseline 900 and gain 50.
- Evidence must include the actual source events, the selected accounts and the valuation window. Effective dates, cutoffs, in-transit transfers, corrected events, provider history coverage, bank evidence and chart drilldowns still need explicit contracts. The arithmetic helper does not validate these and is not wired to a user-visible return.

## Branch implementation draft — 2026-12-30

The original helper above still requires equal-value verified pairs. The newer user-review path permits an explicit confirmation of two different USD amounts, preserves both source amounts and warns that the difference affects estimated gain. No pair is confirmed automatically. A paired transfer is internal only within the selected portfolio; a single selected account retains its own external leg. A source change makes an existing decision stale and reversible.

Plaid cash contributions and withdrawals use the provider's signed amounts; a positive `buy`/`contribution` can itself represent the contribution. Trades, dividends and fees are internal activity, not fresh deposits. A possible cash/contribution-purchase duplicate, unknown event, unvalued in-kind transfer or transfer in transit prevents an unqualified estimate. Valuation-date activity prevents gain when ordering relative to the observation is unknown. Gain uses flows between the two common observed valuation dates, which can differ from the requested activity range.

Successful requests are tracked as requested windows, not certified completeness. Provider omissions, cached balances, duplicate linked accounts and missing history can still affect estimates. This branch draft does not establish full reconciliation, solve bank-side funding, implement the planned charts or satisfy independent verification. The existing milestone prerequisites and release gates remain in effect.
