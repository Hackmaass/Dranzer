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
| 4 | Photo proof | Astra | proved | `test_evidence.py::test_copies_and_similar_roads`, `test_photo_details.py`: a doubtful photo holds a real case |
| 5 | Silent citizens, poor internet | Helium | proved | `test_silence.py::test_30_days_of_silence_sends_two_reminders_and_leaves_case_open`, `outbox.test.mjs` |
| 6 | Recurring hotspots | Astra | proved | `test_hotspots.py::test_the_demo_shows_both_patterns_and_saves_nothing` |
| 7 | Reopening and escalation | Opus | proved | `test_escalation.py::test_the_demo_check`: dispute, clock +25 h, both steps and all deadlines under one ID |

States: planned, building, merged, proved.

## What is open

- **Extension 1:** the teammate on `main`. Afterwards `policy_link.py` asks the new rules; nothing else has to change.
- **The real app and dashboard** show nothing of extensions 2 to 7 yet: the UI teammate works with [API.md](docs/extensions/API.md). Until then the
  [console](docs/extensions/DEMO.md) shows all six.
- The pull request from `extensions` to `main` waits for a decision. Merging it changes the live system.
- Pull request 8 (new name, `rebrand/takrarsathi`) and this branch change the same lines in `observability.py` and `webhook_service.py`. Whichever goes
  into `main` second has to join these two files by hand.
- Photos were tested with drawn pictures only. Try some real ones before the demo.

## Log

- 30 December, 00:50, joined: both teammates merged (pull requests 7 and 9), 6 of 6 demo checks passed in `scripts/extension_demo.py` and in the
  console in a real browser, at laptop and phone size. 1,644 passed, 6 skipped in memory; all 330 extension tests also
  pass on PostgreSQL 16.
- 29 December, 23:58, connection point for photo review: 1,597 passed, 6 skipped in memory; all 283 extension tests also pass on PostgreSQL.
  `scripts/extension_demo.py`: 3 of 6 demo checks passed (2, 3, 7); 4, 5 and 6 are missing, not failed.
- 23:49, extension 2: 1,586 passed, 6 skipped in memory; all 272 extension tests also pass on PostgreSQL.
- 23:43, extension 3: 1,372 passed, 6 skipped in memory; the extension tests also pass on PostgreSQL.
- 23:37, extension 7: 1,345 passed, 6 skipped in memory; the 31 extension tests also pass on PostgreSQL 16.
- 23:32, foundation ready: records, demo clock, hooks, rules, automatic loading. 1,334 passed, 6 skipped (in memory).
- Branch prepared from `continuationmain` at `ca85338`; brief and harness added.
