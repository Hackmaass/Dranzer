# Progress: helium

Tick only after the tests passed. Add the commit and one line of proof.

- [x] H0 Demo console: plain HTML/CSS/JS console under `extension-console/` with live officer login and demo clock, 6 keyboard-accessible tabs marked "Example, not live", textContent-only rendering, served at `/extension-console/` in development (1,345 passed, 6 skipped).
- [x] H1 Sending again: standalone zero-import IndexedDB outbox in `extension-console/outbox.js` (FIFO, Web Locks + lease, same `message_id`, auto-delete on 2xx, `clear()` for logout), 10-line guide in `docs/extensions/OFFLINE_FOR_UI.md`, 5 Node offline checks passed (`lost response`, `two tabs with/without Web Locks`, `close & reopen`, `logout wipe`).
- [ ] H2 Silence
- [ ] H3 Real answers
- [ ] H4 Demo script

## Now
Next: H2 (Extension 5 silence backend and tests).

## Asks
None.

## API for the UI teammate
Nothing yet.
