---
id: 070-spending-integrity
title: Trustworthy spending and review with Plaid alone
status: in-progress
owner: Codex
created: 2026-12-28
revision: 2
---

## Goal

Count purchases once across accounts and show what is unresolved. Read [the intent](spirit.md), [requirements and design](artifacts/SI-01-plan.md) and [baseline inventory](artifacts/SI-01-inventory.md).

## Delivery

- SI-01 freezes policy changes and tests. SI-02 is the standalone maintenance release. SI-03 through SI-07 form the complete spending and review release, gated by SI-08. SI-09 is a separate optional feasibility study.
- Preserve CF and PI evidence. Reference PI-12's unfinished visual verification separately. Use FI-06's review concept here. Do not duplicate the backlog or claim other work complete.
- Each slice starts with failing independent expectations, then implementation and separate verification. Submit policy changes for explicit review before replacing any frozen tests. Leave tests intact if the contract has not changed. Log commands, revision, verdict and limitations in the tasks.
- Use the repository scanner to refresh generated indexes. Recheck main and investment PR #27 before integration. The archive contains proposed additive documents only.

## Revision Log

- 2026-12-28 — [Branch implementation, policy changes and remaining checks](artifacts/SI-08-branch.md). Release acceptance remains open.

- rev 2 (2026-12-28) — Include Data Health with passing checks and all open issues.
- rev 1 (2026-12-28) — Proposed after the household card repayment incident and independent consolidation review.
