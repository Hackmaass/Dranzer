# Progress: extensions 2 to 7

Only the Opus lane edits this file, after every prompt and every merge. Live detail per lane:
[opus](docs/extensions/progress/opus.md), [astra](docs/extensions/progress/astra.md), [helium](docs/extensions/progress/helium.md).
Rules and files: [contract](docs/extensions/CONTRACT.md).

**Foundation ready:** yes, on `extensions`. **Start time:** 29 December 2026, 23:17. **Tests at the start:** 1,314 passed, 6 skipped (in memory).

| # | Extension | Lane | State | Proof of the demo check |
|---|---|---|---|---|
| 1 | Live policy and schema changes, with MCP | Teammate on `main` | not in this plan | |
| 2 | Attacks and prompt injection | Opus | proved | `test_security.py::test_the_water_complaint_goes_on_and_the_rights_stay`, and 29 attacks in 3 languages in each input |
| 3 | Dependencies and hand-off loops | Opus | proved | `test_tasks.py`: `test_the_road_waits_for_the_pipe_and_the_light_does_not`, `test_a_loop_without_progress_stops_and_the_senior_officer_is_named` |
| 4 | Photo proof | Astra | planned | |
| 5 | Silent citizens, poor internet | Helium | planned | |
| 6 | Recurring hotspots | Astra | planned | |
| 7 | Reopening and escalation | Opus | proved | `test_escalation.py::test_the_demo_check`: dispute, clock +25 h, both steps and all deadlines under one ID |

States: planned, building, merged, proved.

## What is open

- **Extensions 4 and 6** (`ext/astra`) and **5, the demo console and `DEMO.md`** (`ext/helium`): no branch and no pull request on GitHub yet.
- After their merge: write their three checks in `scripts/extension_demo.py`, then run all tests on both stores again.
- The photo review was tested only with a stand-in for `evidence.review`.
- **Extension 1:** the teammate on `main`.
- API for the UI: [API.md](docs/extensions/API.md).

## Log

- 29 December, 23:58, connection point for photo review: 1,597 passed, 6 skipped in memory; all 283 extension tests also pass on PostgreSQL.
  `scripts/extension_demo.py`: 3 of 6 demo checks passed (2, 3, 7); 4, 5 and 6 are missing, not failed.
- 23:49, extension 2: 1,586 passed, 6 skipped in memory; all 272 extension tests also pass on PostgreSQL.
- 23:43, extension 3: 1,372 passed, 6 skipped in memory; the extension tests also pass on PostgreSQL.
- 23:37, extension 7: 1,345 passed, 6 skipped in memory; the 31 extension tests also pass on PostgreSQL 16.
- 23:32, foundation ready: records, demo clock, hooks, rules, automatic loading. 1,334 passed, 6 skipped (in memory).
- Branch prepared from `continuationmain` at `ca85338`; brief and harness added.
