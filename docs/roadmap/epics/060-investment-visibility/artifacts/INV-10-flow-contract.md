# Investment flow arithmetic draft

This draft covers the arithmetic after source evidence and period coverage have been validated. It does not establish that Plaid supplies a complete activity history or that a given event is an external flow.

- Amounts are nonnegative USD values. An inflow contributes to gross deposits and an outflow to gross withdrawals.
- For a selected account set, a verified pair whose two accounts are selected is internal. When only one account is selected, its leg is an external flow for that account.
- A transfer pair requires two distinct accounts, opposite directions and equal supported values. A missing, conflicting, unvalued, cross-currency or duplicate leg cannot be assumed to cancel.
- Opening capital plus gross deposits minus gross withdrawals is the capital baseline. Ending observed value minus that baseline is total gain, including income and fees, not pure price appreciation.
- Opening 1,000, deposit 200 and closing 1,250 yields baseline 1,200 and gain 50. Opening 1,000, withdrawal 100 and closing 950 yields baseline 900 and gain 50.
- Evidence must include the actual source events, the selected accounts and the valuation window. Effective dates, cutoffs, in-transit transfers, corrected events, provider history coverage, bank evidence and chart drilldowns still need explicit contracts. The arithmetic helper does not validate these and is not wired to a user-visible return.
