# Harness: finish everything

Base: `main` at `296c1aa`. All work stays on this computer: commit on local `main`, never push (a push deploys).
Run the prompts in order. Each ends with its tests, a commit and a tick. The look of the apps does not change.

Rules for every prompt:
- A failing test first. Never weaken a test or a safety rule.
- AI proposes; fixed rules and signed-in officers decide. Protected cases: no words, names or numbers leave the system.
- Nothing is sent to a real person unless the owner sets `NOTIFICATION_MODE=live` and the keys. The calls code stays as it is.
- Never print or copy a key. Works without any key.

## Prompts

- [x] **U1 Sign in by role.** On this computer the officer page offers every role, department and taluka with one click and no
  password. The server refuses this when it is not a development server with its data in memory.
- [x] **U2 The Android app.** Run the real app on an Android emulator. A person must see at once where to begin: language, "continue
  without a number", name and number. Then walk through: sign in, file a complaint, my complaints, log out. Fix what cannot be reached.
- [x] **U3 Alerts that arrive (requirement 9).** A late or escalated case goes to the phone and mail of the person who has it now, once
  for each step. Measure the delay risk again and give it the best honest score that the data allow.
- [x] **U4 Work orders for each step (requirement 11).** Routed, resolved and escalated each send a signed order to the department. On this
  computer a mock department receives them over HTTP, so nothing is only "simulated".
- [x] **U5 Updates by WhatsApp, SMS and mail (requirement 17).** Each change of status goes out by itself, in the language of the citizen, only
  to a checked number, never for a protected case.
- [x] **U6 What Omkar left open.** Go through "What is open" in `HANDOFF.md` and finish what needs no key and no person.
- [x] **U7 Demo video (requirement 25).** A script that records the three scenes in a real browser and makes one video of 2 to 5 minutes.
- [x] **U8 Test everything.** All tests in memory and on PostgreSQL, 7 of 7 demo checks, both browser journeys, the Android walk. Then update
  `REQUIREMENTS.md`, `HANDOFF.md` and this file with what works, what does not, and what only the owner can give.

## Result, 30 December

| Prompt | What came out |
|---|---|
| U1 | "Open as a role" below the sign-in form, only on a developer's computer. 404 everywhere else |
| U2 | Three faults repaired, seen on an Android emulator: the logo hid the sign-in form, the keyboard hid the buttons, **photos never left the phone**. Not tried: location, a real phone, real speech |
| U3 | One message for each late or escalated step. Delay risk measured on unseen cases: 0.63. A cleverer model was not better, so the fixed alerts stay |
| U4 | Routed, resolved and escalated reach a mock department over HTTP with a signature |
| U5 | WhatsApp, else SMS, and mail. Tested with stand-ins only: no key was used and nobody was contacted |
| U6 | Names after a title are hidden; who closed a case cannot close it again after "not fixed". On PostgreSQL reminders lost their language and an officer's question was never repeated: repaired |
| U7 | `tests/demo_video.mjs`. It found that the fixed words did not know "पोर" and "लेकरू" for a child in danger: repaired |
| U8 | 1,877 tests in memory, 477 on PostgreSQL (before the last word change), 7 of 7 demo checks, 12 citizen and 9 officer journeys |
| Open | Keys and live mode, real phones, incoming calls and videos from citizens (a teammate's part), the type shown before "yes" can differ from the filed type (an officer then checks) |
