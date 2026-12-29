# Progress: helium

Tick only after the tests passed. Add the commit and one line of proof.

- [x] H0 Demo console: plain HTML/CSS/JS console under `extension-console/` with live officer login and demo clock, 6 keyboard-accessible tabs marked "Example, not live", textContent-only rendering, served at `/extension-console/` in development (1,345 passed, 6 skipped).
- [x] H1 Sending again: standalone zero-import IndexedDB outbox in `extension-console/outbox.js` (FIFO, Web Locks + lease, same `message_id`, auto-delete on 2xx, `clear()` for logout), 10-line guide in `docs/extensions/OFFLINE_FOR_UI.md`, 5 Node offline checks passed (`lost response`, `two tabs with/without Web Locks`, `close & reopen`, `logout wipe`).
- [x] H2 Silence: `backend/app/extensions/silence/` with `waiting_for(repo, grievance_id)`, hooks (`status_changed`, `disputed`, `sweep`), 24 h / 72 h in-app reminders in `mr`/`hi`/`en` keyed `target|question|number`, urgent/protected flagged for a person at 24 h with zero case words leaked, unfinished report draft save/reopen/complete for owner only, and `GET /api/extensions/silence` (`289 passed` across `tests/extensions/`).
- [x] H3 Real answers: upgraded `extension-console/` tabs to live APIs for security log (2), task flow boxes with arrows & live transfer (3), live IndexedDB `outbox.js` + silence list (5), escalation timeline (7), and 3-column photo pairs (4) + hotspot comparison (6) falling back cleanly to `"Example, not live"` until Astra merges; keyboard-accessible, phone/laptop responsive, `textContent`-only (`H3 console + all 5 live APIs verified 200`, `outbox: all 5 offline checks passed`).
- [ ] H4 Demo script

## Now
Next: H4 (`docs/extensions/DEMO.md` and fresh-start walkthrough check).

## Asks
None.

## API for the UI teammate
- `GET /api/extensions/silence` (officer): `{items, summary}` of silent/waiting cases the officer may open (`grievance_id, case_status, question, language, waiting_since, waiting_hours, urgent, protected, reminders_sent, status, stopped, escalated_for_person, auto_closed: false, prompt, reminders`). Drafts never appear here; protected cases hide `prompt` and use neutral in-app text.
- `GET /api/extensions/silence/{grievance_id}` (officer): waiting state and reminder list for one case.
- `POST /api/extensions/silence/{grievance_id}/ask` (officer): `{prompt, language, urgent}` to wait for a missing detail.
- `POST /api/extensions/silence/{grievance_id}/answered` (officer): stop missing-detail reminders (never closes a case).
- `POST /api/extensions/silence/drafts`, `GET /api/extensions/silence/drafts/{draft_id}`, `POST /api/extensions/silence/drafts/{draft_id}/complete` (citizen owner only): save, reopen at the same `resume_step`, and complete an unfinished report.
- `extension-console/outbox.js`: standalone IndexedDB outbox (see `docs/extensions/OFFLINE_FOR_UI.md`).
