# Progress: opus

Tick only after the tests passed. Add the commit and one line of proof.

- [x] O0 Foundation: 20 new tests; all 1,334 pass in memory (6 skipped). Two threads with one key make one record, a rollback
  removes records, the clock is refused in production. The commit is "Foundation for extensions 2 to 7".
- [x] O1 Escalation: the demo check, one level for each check, a trigger counts once with 8 threads, a protected case shows no
  words. 1,345 pass in memory, 31 extension tests on PostgreSQL. The commit is "Extension 7".
- [ ] O2 Dependencies
- [ ] O3 Security
- [ ] O4 Join and full tests
- [ ] O5 Finish

## Now
Next: O2. Tests on PostgreSQL run on a portable server, because Docker does not start on this computer (no WSL).

## Asks
None.

## API for the UI teammate
`GET` and `POST /api/extensions/clock` (district head, development only): `{"advance_hours": 48}` or `{"reset": true}` gives
`{now, shifted_hours, escalated_ids}`.

`GET /api/extensions/escalation?mine=true`: open escalated cases that this officer may see: `grievance_id, status, level (0 to 2),
owner {role, title, department}, due_at, needs_person`.
`GET /api/extensions/escalation/{case}/timeline`: `filed_at, age_hours, original_due_at, level, owner, due_at, needs_person, items`. An
item has `at` and `kind`: `filed`, `decision`, `proof`, `escalation` (`trigger, reason, from, owner, old_due_at, due_at`) or `needs_person`.

## Notes for Astra and Helium
- `status_changed` gets `before` as text, the old status. It fires when `update_grievance` has the old status in `only_if`.
- A record's `created_at` is real time. Put times that count into `data`, from `clock.now(repo)`.
- `store.change` raises `KeyError` when there is no such record. `data` must be plain JSON: times as `isoformat()` text.
- A hook can be lost when the server stops at the wrong moment. Look again in `sweep` for what must not be missed.
- The router needs no prefix. The loader adds `/api/extensions/<name>`.
