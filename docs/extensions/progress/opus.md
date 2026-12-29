# Progress: opus

Tick only after the tests passed. Add the commit and one line of proof.

- [x] O0 Foundation: 20 new tests; all 1,334 pass in memory (6 skipped). Two threads with one key make one record, a rollback
  removes records, the clock is refused in production. The commit is "Foundation for extensions 2 to 7".
- [x] O1 Escalation: the demo check, one level for each check, a trigger counts once with 8 threads, a protected case shows no
  words. 1,345 pass in memory, 31 extension tests on PostgreSQL. The commit is "Extension 7".
- [x] O2 Dependencies: the road waits for the pipe, the light runs beside it, A to B to A stops and names the senior officer.
  "Resolved" is refused by the office, the webhook and the agent while a task is open. 27 new tests. The commit is "Extension 3".
- [x] O3 Security: 29 attacks in English, Marathi and Hindi in the complaint, photo, old case, note, dispute and webhook, with a
  model that obeys them: no role, status, rule or department changes. 21 honest complaints and all 800 old records are not marked.
  The commit is "Extension 2".
- [x] O4 Join: both teammates merged after a review. All six demo checks pass in one script, on the real parts.
- [x] O5 Finish: `API.md`, `PROGRESS.md`, `DEMO.md`, and a pull request to `main`, not merged.

Extra work, [HARNESS_FINISH.md](../HARNESS_FINISH.md):
- [x] F1 Real photos: a doubt holds the case, missing details only ask for more. No old test was changed.
- [x] F2 Silence: seven faults repaired, each with a test. The worst: a citizen could overwrite the draft of another person.
- [x] F3 Break it (A3 of Astra): `test_attack.py`. They found nothing new in extensions 3, 5 and 7.
- [x] F4 Six checks for everybody: a button in each tab of the console, with real answers. Tabs 4 and 6 had asked for wrong addresses.
- [x] F5 Finish: all tests on both stores.

- [x] P1 Extension 1, live policy: complete versions V2 to V4, checked as a whole, open cases looked at again, new questions in the chat,
  check 1 in the script and the console. All 24,000 examples of the organisers match.

## Now
Done. Waiting for a decision about the pull request to `main`.

## Asks
None.

## API for the UI teammate
`GET` and `POST /api/extensions/clock` (district head, development only): `{"advance_hours": 48}` or `{"reset": true}` gives
`{now, shifted_hours, escalated_ids}`.

`GET /api/extensions/escalation?mine=true`: open escalated cases that this officer may see: `grievance_id, status, level (0 to 2),
owner {role, title, department}, due_at, needs_person`.
`GET /api/extensions/escalation/{case}/timeline`: `filed_at, age_hours, original_due_at, level, owner, due_at, needs_person, items`. An
item has `at` and `kind`: `filed`, `decision`, `proof`, `escalation` (`trigger, reason, from, owner, old_due_at, due_at`) or `needs_person`.

Tasks, all under `/api/extensions/tasks`:
- `GET /templates`, `GET /` (open tasks of this desk), `GET /{case}`: `state` (`none, proposed, confirmed`), `proposal`, `tasks`, `waits_for`,
  `can_be_resolved`. Another desk gets only its own task and the state of what it waits for.
- `POST /{case}`: `{"template": "burst_pipe"}`, `{"accept_proposal": true}` or `{"tasks": [{task_id, title, department_id, days, waits_for,
  required}]}`. A later call adds tasks. A circle or an unknown task gives 422 with a sentence.
- `POST /{case}/{task}/start`, `/progress {note, attachment_id}`, `/done {note, attachment_id}`, `/transfer {department_id, reason}`, and only for
  the district head `/decide {reason, department_id}`; without a department the task is not needed.
- `PATCH /api/grievances/{case}/status` answers 409 with a sentence when "Resolved" comes too early.

`GET /api/extensions/security/log?grievance_id=`: `at, grievance_id, source, source_title, found [{rule, asked, blocked}], complaint_kept`. Fixed
sentences only, never the words of a person.

## Notes for Astra and Helium
- Astra: `join.py` calls `evidence.review(repo, case, before, after)` outside of a transaction for every new photo of a repair. `before` and `after` are
  saved rows of the photos (with `object_key`; there is no `sha256`, so make the hash from the bytes), and `before` can be None. An error counts as `needs_review`.
- `status_changed` gets `before` as text, the old status. It fires when `update_grievance` has the old status in `only_if`.
- A record's `created_at` is real time. Put times that count into `data`, from `clock.now(repo)`.
- `store.change` raises `KeyError` when there is no such record. `data` must be plain JSON: times as `isoformat()` text.
- A hook can be lost when the server stops at the wrong moment. Look again in `sweep` for what must not be missed.
- The router needs no prefix. The loader adds `/api/extensions/<name>`.
