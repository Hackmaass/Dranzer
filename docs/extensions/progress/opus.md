# Progress: opus

Tick only after the tests passed. Add the commit and one line of proof.

- [x] O0 Foundation: 20 new tests; all 1,334 pass in memory (6 skipped). Two threads with one key make one record, a rollback
  removes records, the clock is refused in production. The commit is "Foundation for extensions 2 to 7".
- [ ] O1 Escalation
- [ ] O2 Dependencies
- [ ] O3 Security
- [ ] O4 Join and full tests
- [ ] O5 Finish

## Now
Next: O1. A run on PostgreSQL is still open: Docker does not start on this computer (no WSL).

## Asks
None.

## API for the UI teammate
`GET` and `POST /api/extensions/clock` (district head, development only): `{"advance_hours": 48}` or `{"reset": true}` gives
`{now, shifted_hours, escalated_ids}`.

## Notes for Astra and Helium
- `status_changed` gets `before` as text, the old status. It fires when `update_grievance` has the old status in `only_if`.
- A record's `created_at` is real time. Put times that count into `data`, from `clock.now(repo)`.
- `store.change` raises `KeyError` when there is no such record. `data` must be plain JSON: times as `isoformat()` text.
- A hook can be lost when the server stops at the wrong moment. Look again in `sweep` for what must not be missed.
- The router needs no prefix. The loader adds `/api/extensions/<name>`.
