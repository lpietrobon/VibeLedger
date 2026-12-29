# Roadmap
[Spending integrity and Data Health](epics/070-spending-integrity/_epic.md) covers Plaid-only reporting, review and validation.


Start with [_registry.md](_registry.md), then open the relevant epic and task.

## What is on main

Reviewed 2026-12-29 at [c06270f](https://github.com/lpietrobon/VibeLedger/commit/c06270f3cdcfe16bc1d1b5b054d5f20cdd5215b6). This tracks merged behavior. The running server revision is unverified.

| Epic | Available on main | Remaining work |
| --- | --- | --- |
| [010 · Trustworthy cashflow](epics/010-trustworthy-cashflow/_epic.md) | Complete under its original scope | None in this epic |
| [020 · Product integrity](epics/020-product-integrity/_epic.md) | 29 of 30 tasks accepted | PI-12 responsive and keyboard verification |
| [030 · Inspectable aggregates](epics/030-inspectable-aggregates/_epic.md) | Evidence contract and Insights charts | Sankey and mover drilldowns, then reconciliation |
| [040 · Timeline spikes](epics/040-timeline-spike-attribution/_epic.md) | Daily detection, selected-day detail and transaction link | Decide how to explain excess after marker removal. Verify complete evidence and controls. |
| [050 · Shared dates](epics/050-shared-date-range-semantics/_epic.md) | Shared date helpers and selector on four screens | Independent comparison selection and cross-screen verification |

The registry tracks acceptance. Some tasks still marked `todo` have code on main because their test-first or verification prerequisites remain open. Check the implementation notes in the epic before scheduling work. The historical test sequence cannot be inferred from a passing suite.

Read an epic's `spirit.md` before choosing an implementation. The
[earlier feature backlog](../finance-intelligence-roadmap.md) is preserved and
deferred; it is not the current execution queue.

Earlier partial work is inventoried in the epic's
[recovered progress report](epics/010-trustworthy-cashflow/artifacts/CF-01-recovered-progress.md).
Read it before redoing an audit or starting a draft implementation.

## Deliverable locations

- Progress, decisions, commands, verdicts, and evidence links live in the task's
  append-only `Execution Log`.
- Substantive audit reports, accounting examples, UX findings, and synthetic-data
  screenshots live in the epic's `artifacts/`, prefixed with the task ID. Link
  each deliverable from its task. Draft snapshots must say whether they are applied
  to the branch and identify their source revision.
- Executable tests/fixtures belong in existing test directories. Lasting product
  instructions belong in existing project documentation.
- A recoverable patch in `artifacts/` is evidence, not accepted application code.
  Keep earlier snapshots intact; give later versions distinct filenames.

## Refresh and validate

From the repository root, using the project's Python environment:

```bash
python -m pip install -r docs/roadmap/requirements.txt
python docs/roadmap/scan.py
```

The scanner regenerates `_registry.md` and `_blocked.md` and exits nonzero on
invalid metadata or dependency/status issues. Run it at session start, after
task changes, and before committing roadmap changes. Never hand-edit its output.
It reads `_epic.md` and `tasks/*.md`; supporting prose such as `spirit.md` and
documents in `artifacts/` are not tasks.

## Coordination

- A `todo` task is ready only when every dependency is `done`. A null
  `assigned_agent` means unassigned; suggested roles live in the task body.
- Assign a task and set it `in-progress` when work actually starts. Do not mark
  dependencies done merely to unblock work. Record evidence and the commit tested
  before completion; append dated entries to the execution log.
- One coordinator owns changes to the registry and epic scope. Independent
  verification is performed by someone other than the implementer of that slice.
- PR #22 has been merged. Base new work on the repository's current canonical
  branch, rechecking remote state before creating an implementation branch. Future
  parallel implementation should use isolated task branches/worktrees and
  coordinated integration.
- On a task pivot, retain the old file in place, mark it `superseded`, set
  `superseded_by` where applicable, and create a new ID. Never reuse IDs or delete
  history. Superseding an epic also requires a revision-log explanation.
- Material scope changes require an epic revision bump and a dated revision-log
  entry. Keep the spirit true to the user's intent rather than to a chosen design.
- `_archive/epics` and `_archive/tasks` are reserved for later archival. For now,
  keep superseded records in place so dependency references remain inspectable.

The first setup commit contains the structure and intent. The following commit
adds the task breakdown. Roadmap status does not imply that draft implementation
has been accepted, pushed, or deployed.
