# Harness: Helium

**Starter prompt:** Read `docs/extensions/CONTRACT.md` and `docs/extensions/HARNESS_HELIUM.md`. Work on branch `ext/helium`, made
from `origin/extensions`. Run prompts H0 to H4 in order without waiting for me. After each one: run the tests, commit, tick
`docs/extensions/progress/helium.md`, push `ext/helium` and open a pull request into `extensions`. If ticks exist, continue at
the first open one. Edit only the files of your lane. Never touch `main`, `continuationmain`, `admin-web` or `citizen-app`.

## H0. Demo console (to 0:45). Needs nothing from Opus
`01_Source_Code/Other_Files/extension-console/`: plain HTML, CSS and JavaScript, no build step, no outside files. It proves extensions 2 to 7
without waiting for the real UI. One page: officer login (`POST /api/auth/officer/login`), clock (current time, plus 1 hour, plus 1 day,
reset), and six tabs, each with one button for the demo check, the result in plain words, and a "raw answer" fold.
Use example answers in `examples.js` until a server part is merged; mark them clearly as "example, not live".
Show all server text with `textContent`, never `innerHTML`: complaints contain attacks on purpose.

## H1. Extension 5, sending (to 1:20)
The app already sends again with the same message ID, and the server answers an ID once. The gap: unsent messages are lost when the
app closes.
- `01_Source_Code/Other_Files/extension-console/outbox.js`: a small, separate module that keeps unsent complaints in IndexedDB, sends them in order when the
  connection returns, and keeps the same ID. No imports, so the UI teammate can copy it into the app. Explain how in 10 lines
  in `docs/extensions/OFFLINE_FOR_UI.md`, with what to delete after sending and at logout, because it holds private text.
- **Test:** the answer is lost after the server saved; two tabs; page closed and opened. Always one case and one number.

## H2. Extension 5, silence (to 2:10)
`silence/`, with the hooks and the clock:
- Waiting for: an unfinished report, a missing answer, "Is it really fixed?".
- First reminder after 24 hours, second after 72, in the chosen language, in the app only. Then stop. Urgent or
  protected cases go to a person at the first missed reply. Key `case|question|number`.
- An answer ends the reminders. **Silence never closes a case and never counts as "fixed".** It stays "waiting for the citizen".
- An unfinished report opens again at the same question. `GET /api/extensions/silence` lists who is silent, for officers.
**Test:** 30 days of silence leave the case open; the same check twice sends one reminder; protected cases get no text about the case.
**Demo check:** disconnect, send, reconnect: one case. Then move the clock and show reminders and the flag.

## H3. Real answers in the console (to 3:15)
Replace the examples as parts are merged. Tabs: 2 attack text and security
log; 3 tasks as boxes with arrows, transfer; 4 two photo pairs in three columns; 5 outbox and silence; 6 one leak against returning
leaks; 7 timeline. Works at laptop and phone size, with the keyboard, and without colour as the only sign.

## H4. Demo and first-time user check (to 3:45)
`docs/extensions/DEMO.md`: one story of 5 minutes that passes all six checks, with a marked place where the teammate shows extension 1, with the exact clicks and a fallback when AI or the internet
is away. Then follow it word for word on a fresh start and report every step that does not match under "Asks".
