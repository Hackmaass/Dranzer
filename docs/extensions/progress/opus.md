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
- [ ] O4 Join and full tests. **Done:** `join.py` (a doubtful photo keeps the case open), `scripts/extension_demo.py`, all tests on both
  stores. **Open:** merging `ext/astra` and `ext/helium`, which are not on GitHub yet, and their three demo checks.
- [ ] O5 Finish. **Done:** `API.md`, `PROGRESS.md`, a draft pull request to `main`, not merged. **Open:** the same steps again after O4.

## Now
Next: the open part of O4. Waiting for `ext/astra` and `ext/helium`; the parts that need them come after their pull requests. Tests on PostgreSQL run on a portable server, because Docker does not start on this computer (no WSL).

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
